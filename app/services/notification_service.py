"""Database-backed reminders generated from the user's own data.

Each auto-generated notification carries a ``dedupe_key`` so running the generator
repeatedly (e.g. on every dashboard load or via a cron job) never duplicates reminders.
"""
from datetime import date, datetime, timedelta

from flask import current_app

from app.extensions import db
from app.models import Assessment, Goal, Internship, Interview, Notification, Semester, Subject, User
from app.services.attendance_service import subject_summary
from app.utils.helpers import utcnow

INTERNSHIP_DAYS = 3
INTERVIEW_HOURS = 48
ASSESSMENT_DAYS = 3
SEMESTER_END_DAYS = 7


def _add(user_id, created, key, **fields):
    exists = db.session.execute(
        db.select(Notification.id).filter_by(user_id=user_id, dedupe_key=key)).first()
    if not exists:
        n = Notification(user_id=user_id, dedupe_key=key, **fields)
        db.session.add(n)
        created.append(n)


def generate_for_user(user_id, today=None) -> list:
    today = today or date.today()
    now = utcnow()
    created = []

    # Internship deadlines (saved = not yet applied)
    for i in db.session.execute(db.select(Internship).filter_by(user_id=user_id, status="saved").where(
            Internship.deadline >= today, Internship.deadline <= today + timedelta(days=INTERNSHIP_DAYS))).scalars():
        days = (i.deadline - today).days
        when = "today" if days == 0 else f"in {days} day{'s' if days > 1 else ''}"
        _add(user_id, created, f"internship:{i.id}:{i.deadline}", notification_type="internship_deadline",
             title=f"Application deadline {when}: {i.company}",
             message=f"The application for {i.role} at {i.company} closes {when} ({i.deadline}).",
             priority="high" if days <= 1 else "medium", related_type="internship", related_id=i.id,
             due_at=datetime.combine(i.deadline, datetime.min.time()))

    # Upcoming interviews
    for iv in db.session.execute(db.select(Interview).filter_by(user_id=user_id, result="pending").where(
            Interview.interview_date >= now,
            Interview.interview_date <= now + timedelta(hours=INTERVIEW_HOURS))).scalars():
        _add(user_id, created, f"interview:{iv.id}:{iv.interview_date.isoformat()}",
             notification_type="interview", title=f"Upcoming interview: {iv.company}",
             message=f"{iv.round_name} for {iv.position} at {iv.company} on "
                     f"{iv.interview_date.strftime('%Y-%m-%d %H:%M')} UTC.",
             priority="high", related_type="interview", related_id=iv.id, due_at=iv.interview_date)

    # Academic: upcoming ungraded assessments and semester end
    for a in db.session.execute(db.select(Assessment).filter_by(user_id=user_id).where(
            Assessment.marks_obtained.is_(None), Assessment.assessment_date >= today,
            Assessment.assessment_date <= today + timedelta(days=ASSESSMENT_DAYS))).scalars():
        _add(user_id, created, f"assessment:{a.id}:{a.assessment_date}", notification_type="academic",
             title=f"{a.assessment_type.title()} coming up: {a.subject.name}",
             message=f"'{a.name}' for {a.subject.name} is on {a.assessment_date}.",
             priority="medium", related_type="assessment", related_id=a.id,
             due_at=datetime.combine(a.assessment_date, datetime.min.time()))
    for s in db.session.execute(db.select(Semester).filter_by(user_id=user_id).where(
            Semester.end_date >= today, Semester.end_date <= today + timedelta(days=SEMESTER_END_DAYS))).scalars():
        _add(user_id, created, f"semester_end:{s.id}:{s.end_date}", notification_type="academic",
             title=f"Semester {s.number} ends soon",
             message=f"Semester {s.number} ends on {s.end_date}. Make sure your marks are up to date.",
             priority="low", related_type="semester", related_id=s.id)

    # Attendance alerts (at most one per subject per ISO week)
    iso_year, iso_week, _ = today.isocalendar()
    current = db.session.execute(db.select(Semester).filter_by(user_id=user_id, is_current=True)).scalars().first()
    stmt = db.select(Subject).filter_by(user_id=user_id)
    if current:
        stmt = stmt.filter_by(semester_id=current.id)
    for subj in db.session.execute(stmt).scalars():
        summary = subject_summary(subj)
        if summary["percentage"] is not None and summary["percentage"] < summary["target"]:
            need = summary["classes_needed_for_target"]
            need_txt = "it can no longer reach the target" if need is None else \
                f"attend the next {need} class{'es' if need != 1 else ''} to reach {summary['target']:g}%"
            _add(user_id, created, f"attendance:{subj.id}:{iso_year}-W{iso_week}",
                 notification_type="attendance", title=f"Low attendance: {subj.name}",
                 message=f"Attendance in {subj.name} is {summary['percentage']}%; {need_txt}.",
                 priority="high" if summary["status"] == "critical" else "medium",
                 related_type="subject", related_id=subj.id)

    # Goals due soon / overdue
    for g in db.session.execute(db.select(Goal).filter_by(user_id=user_id).where(
            Goal.status.in_(("pending", "in_progress")), Goal.target_date.is_not(None),
            Goal.target_date <= today + timedelta(days=1))).scalars():
        if g.target_date < today:
            key, title, prio = f"goal_overdue:{g.id}:{g.target_date}", f"Overdue goal: {g.title}", "high"
            msg = f"'{g.title}' was due on {g.target_date} ({g.progress}% done)."
        else:
            key, title, prio = f"goal_due:{g.id}:{g.target_date}", f"Goal due soon: {g.title}", "medium"
            msg = f"'{g.title}' is due on {g.target_date} ({g.progress}% done)."
        _add(user_id, created, key, notification_type="goal", title=title, message=msg, priority=prio,
             related_type="goal", related_id=g.id)

    db.session.commit()
    return created


def generate_all(today=None) -> int:
    """For schedulers: `flask generate-notifications`."""
    total = 0
    for (uid,) in db.session.execute(db.select(User.id).filter_by(is_active=True)):
        total += len(generate_for_user(uid, today))
    current_app.logger.info("Generated %s notifications", total)
    return total
