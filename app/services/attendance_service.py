"""Attendance calculations.

* Cancelled sessions are recorded but excluded from "conducted" classes.
* With zero conducted classes the percentage is ``None`` (undefined, not 0 %).
* Classes needed to reach target t (as a fraction) given p present out of c conducted:
      smallest x >= 0 with (p + x) / (c + x) >= t   =>   x = ceil((t*c - p) / (1 - t))
  For t == 100 % the target is unreachable once any class has been missed.
* Classes that can be skipped while staying >= t:  largest y with p / (c + y) >= t
      => y = floor(p / t - c)
"""
import math
from collections import OrderedDict, defaultdict
from datetime import timedelta

from flask import current_app

from app.extensions import db
from app.models import AttendanceRecord, Semester, Subject
from app.utils.helpers import pct


def counts(records):
    present = sum(1 for r in records if r.status == "present")
    absent = sum(1 for r in records if r.status == "absent")
    cancelled = sum(1 for r in records if r.status == "cancelled")
    return present, absent, cancelled


def classes_needed(present: int, conducted: int, target: float):
    """Consecutive classes to attend to reach target %. None = unreachable."""
    t = target / 100.0
    if conducted == 0 or present / conducted >= t:
        return 0
    if t >= 1:
        return None
    # Small epsilon guards against float error on exact boundaries.
    return max(0, math.ceil((t * conducted - present) / (1 - t) - 1e-9))


def classes_can_skip(present: int, conducted: int, target: float):
    t = target / 100.0
    if t <= 0:
        return None  # unlimited
    if conducted == 0:
        return 0
    return max(0, math.floor(present / t - conducted + 1e-9))


def summarize(records, target: float) -> dict:
    present, absent, cancelled = counts(records)
    conducted = present + absent
    percentage = pct(present, conducted)
    status = "no_data"
    if percentage is not None:
        status = "safe" if percentage >= target else (
            "warning" if percentage >= target - 10 else "critical")
    return {
        "present": present,
        "absent": absent,
        "cancelled": cancelled,
        "conducted": conducted,
        "total_recorded": len(records),
        "percentage": percentage,
        "target": target,
        "status": status,
        "classes_needed_for_target": classes_needed(present, conducted, target),
        "classes_can_skip": classes_can_skip(present, conducted, target),
    }


def _records(user_id, subject_ids=None, start=None, end=None):
    stmt = db.select(AttendanceRecord).filter_by(user_id=user_id)
    if subject_ids is not None:
        stmt = stmt.where(AttendanceRecord.subject_id.in_(subject_ids))
    if start:
        stmt = stmt.where(AttendanceRecord.date >= start)
    if end:
        stmt = stmt.where(AttendanceRecord.date <= end)
    return db.session.execute(stmt.order_by(AttendanceRecord.date, AttendanceRecord.period)).scalars().all()


def _subjects(user_id, semester_id=None):
    stmt = db.select(Subject).filter_by(user_id=user_id)
    if semester_id:
        stmt = stmt.filter_by(semester_id=semester_id)
    return db.session.execute(stmt.order_by(Subject.id)).scalars().all()


def current_semester_id(user_id):
    sem = db.session.execute(
        db.select(Semester).filter_by(user_id=user_id, is_current=True)
    ).scalars().first()
    return sem.id if sem else None


def subject_summary(subject: Subject, target=None, start=None, end=None) -> dict:
    target = target if target is not None else (
        subject.attendance_target or current_app.config["DEFAULT_ATTENDANCE_TARGET"])
    records = _records(subject.user_id, [subject.id], start, end)
    return {"subject_id": subject.id, "subject_name": subject.name,
            "semester_id": subject.semester_id, **summarize(records, target)}


def overview(user_id, semester_id=None, target=None, start=None, end=None) -> dict:
    default_target = target if target is not None else current_app.config["DEFAULT_ATTENDANCE_TARGET"]
    subjects = _subjects(user_id, semester_id)
    per_subject = [subject_summary(s, target, start, end) for s in subjects]
    all_records = _records(user_id, [s.id for s in subjects], start, end)
    overall = summarize(all_records, default_target)
    return {
        "overall": overall,
        "subjects": per_subject,
        "below_target": [s for s in per_subject if s["status"] in ("warning", "critical")],
        "semester_id": semester_id,
    }


def trends(user_id, period="week", subject_id=None, start=None, end=None) -> dict:
    """Attendance % per week/month plus running cumulative %."""
    records = _records(user_id, [subject_id] if subject_id else None, start, end)
    buckets = OrderedDict()
    for r in records:
        if period == "month":
            key = r.date.strftime("%Y-%m")
        elif period == "day":
            key = r.date.isoformat()
        else:
            monday = r.date - timedelta(days=r.date.weekday())
            key = monday.isoformat()
        buckets.setdefault(key, []).append(r)
    series, cum_p, cum_c = [], 0, 0
    for key, recs in buckets.items():
        p, a, c = counts(recs)
        cum_p += p
        cum_c += p + a
        series.append({"period": key, "present": p, "absent": a, "cancelled": c,
                       "percentage": pct(p, p + a), "cumulative_percentage": pct(cum_p, cum_c)})
    return {"period": period, "series": series}


def analytics(user_id, semester_id=None) -> dict:
    """Weekday patterns, streaks of absence and best/worst subjects."""
    subjects = _subjects(user_id, semester_id)
    records = _records(user_id, [s.id for s in subjects])
    weekday = defaultdict(lambda: [0, 0])
    for r in records:
        if r.status == "cancelled":
            continue
        weekday[r.date.weekday()][0 if r.status == "present" else 1] += 1
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    by_weekday = [{"weekday": names[d], "present": v[0], "absent": v[1], "percentage": pct(v[0], v[0] + v[1])}
                  for d, v in sorted(weekday.items())]

    # Longest run of consecutive absent sessions (chronological across subjects).
    longest, run = 0, 0
    for r in records:
        if r.status == "absent":
            run += 1
            longest = max(longest, run)
        elif r.status == "present":
            run = 0

    ov = overview(user_id, semester_id)
    ranked = sorted([s for s in ov["subjects"] if s["percentage"] is not None], key=lambda s: s["percentage"])
    worst_day = min((d for d in by_weekday if d["percentage"] is not None),
                    key=lambda d: d["percentage"], default=None)
    _, _, cancelled = counts(records)
    return {
        "overall": ov["overall"],
        "by_weekday": by_weekday,
        "most_missed_weekday": worst_day["weekday"] if worst_day else None,
        "longest_absence_streak": longest,
        "cancelled_sessions": cancelled,
        "best_subject": ranked[-1] if ranked else None,
        "worst_subject": ranked[0] if ranked else None,
        "subjects_below_target": ov["below_target"],
        "recent_trend": trends(user_id, "week")["series"][-6:],
    }
