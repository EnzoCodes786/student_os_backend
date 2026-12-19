"""Goals and productivity analytics."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from app.extensions import db
from app.models import ActivityLog, Goal
from app.models.productivity import GOAL_TYPES
from app.utils.helpers import pct, utcnow

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def sync_goal_state(goal: Goal, data: dict):
    """Keep status/progress/completed_at consistent after an update."""
    if data.get("status") == "completed" or (goal.progress == 100 and "status" not in data):
        goal.status, goal.progress = "completed", 100
    elif goal.status == "completed" and goal.progress < 100:
        goal.status = "in_progress"
    elif goal.status == "pending" and 0 < goal.progress < 100:
        goal.status = "in_progress"
    if goal.status == "completed":
        goal.completed_at = goal.completed_at or utcnow()
    else:
        goal.completed_at = None


def is_overdue(goal: Goal, today=None):
    today = today or date.today()
    return bool(goal.target_date and goal.target_date < today
                and goal.status not in ("completed", "abandoned"))


def goal_stats(user_id, today=None) -> dict:
    today = today or date.today()
    goals = db.session.execute(db.select(Goal).filter_by(user_id=user_id)).scalars().all()

    def block(items):
        active = [g for g in items if g.status != "abandoned"]
        done = [g for g in active if g.status == "completed"]
        return {"total": len(items), "completed": len(done),
                "in_progress": sum(1 for g in items if g.status == "in_progress"),
                "pending": sum(1 for g in items if g.status == "pending"),
                "abandoned": len(items) - len(active),
                "overdue": sum(1 for g in items if is_overdue(g, today)),
                "completion_percentage": pct(len(done), len(active)),
                "average_progress": round(sum(g.progress for g in active) / len(active), 2) if active else None}

    week_start = today - timedelta(days=today.weekday())
    return {
        "overall": block(goals),
        "by_type": {t: block([g for g in goals if g.goal_type == t]) for t in GOAL_TYPES},
        "today": block([g for g in goals if g.goal_type == "daily" and g.target_date == today]),
        "completed_this_week": sum(1 for g in goals if g.completed_at and g.completed_at.date() >= week_start),
        "upcoming": [{"id": g.id, "title": g.title, "goal_type": g.goal_type,
                      "target_date": g.target_date.isoformat(), "progress": g.progress}
                     for g in sorted((g for g in goals if g.target_date and g.target_date >= today
                                      and g.status not in ("completed", "abandoned")),
                                     key=lambda g: g.target_date)[:5]],
    }


def _activities(user_id, start, end):
    return db.session.execute(
        db.select(ActivityLog).filter_by(user_id=user_id)
        .where(ActivityLog.activity_date >= start, ActivityLog.activity_date <= end)
    ).scalars().all()


def study_hours(user_id, days=30, today=None, study_only=False) -> dict:
    today = today or date.today()
    start = today - timedelta(days=days - 1)
    acts = _activities(user_id, start, today)
    if study_only:
        acts = [a for a in acts if a.activity_type in ("study", "revision", "exam_prep", "reading")]
    per_day = defaultdict(int)
    for a in acts:
        per_day[a.activity_date] += a.duration_minutes
    series = [{"date": (start + timedelta(days=i)).isoformat(),
               "hours": round(per_day.get(start + timedelta(days=i), 0) / 60, 2)} for i in range(days)]
    total = sum(per_day.values())
    return {"days": days, "total_hours": round(total / 60, 2),
            "average_hours_per_day": round(total / 60 / days, 2), "series": series}


def productivity_stats(user_id, days=30, today=None) -> dict:
    today = today or date.today()
    start = today - timedelta(days=days - 1)
    acts = _activities(user_id, start, today)
    prev = _activities(user_id, start - timedelta(days=days), start - timedelta(days=1))
    total = sum(a.duration_minutes for a in acts)
    prev_total = sum(a.duration_minutes for a in prev)
    active_days = {a.activity_date for a in acts}
    by_type = Counter()
    by_weekday = Counter()
    for a in acts:
        by_type[a.activity_type] += a.duration_minutes
        by_weekday[a.activity_date.weekday()] += a.duration_minutes
    ratings = [a.focus_rating for a in acts if a.focus_rating]
    best_day = max(by_weekday.items(), key=lambda kv: kv[1])[0] if by_weekday else None

    # current streak of consecutive active days (ending today or yesterday)
    all_days = {a.activity_date for a in _activities(user_id, today - timedelta(days=365), today)}
    anchor = today if today in all_days else today - timedelta(days=1)
    streak = 0
    while anchor in all_days:
        streak += 1
        anchor -= timedelta(days=1)

    return {
        "window_days": days,
        "total_hours": round(total / 60, 2),
        "active_days": len(active_days),
        "consistency_percentage": pct(len(active_days), days),
        "average_hours_per_active_day": round(total / 60 / len(active_days), 2) if active_days else 0,
        "hours_by_type": {k: round(v / 60, 2) for k, v in by_type.most_common()},
        "hours_by_weekday": {WEEKDAYS[k]: round(v / 60, 2) for k, v in sorted(by_weekday.items())},
        "most_productive_weekday": WEEKDAYS[best_day] if best_day is not None else None,
        "average_focus_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "previous_period_hours": round(prev_total / 60, 2),
        "change_vs_previous_percentage": round((total - prev_total) * 100 / prev_total, 2) if prev_total else None,
        "current_activity_streak": streak,
        "sessions": len(acts),
    }
