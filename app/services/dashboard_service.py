"""Aggregates every module's analytics service into one dashboard payload."""
from app.extensions import db
from app.models import Notification
from app.services import (
    academic_service, attendance_service, career_service, dsa_service, productivity_service,
)


def build_dashboard(user_id) -> dict:
    cgpa = academic_service.cgpa_summary(user_id)
    semesters = academic_service.semester_performance(user_id)
    current_sem = attendance_service.current_semester_id(user_id)
    attendance = attendance_service.overview(user_id, current_sem)
    dsa = dsa_service.overview(user_id)
    internships = career_service.internship_stats(user_id)
    projects = career_service.project_stats(user_id)
    skills = career_service.skill_stats(user_id)
    productivity = productivity_service.productivity_stats(user_id, 7)
    goals = productivity_service.goal_stats(user_id)
    interviews = career_service.interview_stats(user_id)
    unread = db.session.execute(db.select(db.func.count(Notification.id)).filter_by(
        user_id=user_id, is_read=False)).scalar()

    latest = next((s for s in reversed(semesters) if s["sgpa"] is not None), None)
    return {
        "academics": {
            "cgpa": cgpa["cgpa"],
            "latest_sgpa": latest["sgpa"] if latest else None,
            "latest_semester": latest["number"] if latest else None,
            "credits_earned": cgpa["credits_earned"],
            "active_backlogs": cgpa["active_backlogs"],
            "sgpa_trend": [{"semester": s["number"], "sgpa": s["sgpa"]} for s in semesters],
        },
        "attendance": {
            "semester_id": current_sem,
            "overall_percentage": attendance["overall"]["percentage"],
            "status": attendance["overall"]["status"],
            "subjects_below_target": [{"subject_id": s["subject_id"], "subject_name": s["subject_name"],
                                       "percentage": s["percentage"],
                                       "classes_needed": s["classes_needed_for_target"]}
                                      for s in attendance["below_target"]],
        },
        "dsa": {k: dsa[k] for k in ("total_solved", "solved_last_7_days", "current_streak",
                                    "longest_streak", "revisions_due", "topics_covered")}
               | {"by_difficulty": {d["difficulty"]: d["solved"] for d in dsa["by_difficulty"]}},
        "internships": {k: internships[k] for k in ("total", "applied", "by_status", "offer_rate",
                                                    "interview_rate", "upcoming_deadlines")},
        "interviews": {"total": interviews["total"], "pass_rate": interviews["pass_rate"],
                       "upcoming": interviews["upcoming"][:3]},
        "projects": {k: projects[k] for k in ("total", "by_status", "average_completion", "deployed")},
        "skills": {k: skills[k] for k in ("total", "avg_proficiency", "skills_at_target",
                                          "learning_hours_last_30_days", "top_skills")},
        "productivity_last_7_days": {k: productivity[k] for k in (
            "total_hours", "active_days", "consistency_percentage", "most_productive_weekday",
            "change_vs_previous_percentage", "current_activity_streak")},
        "goals": {"completion_percentage": goals["overall"]["completion_percentage"],
                  "overdue": goals["overall"]["overdue"], "today": goals["today"],
                  "by_type": {t: v["completion_percentage"] for t, v in goals["by_type"].items()},
                  "upcoming": goals["upcoming"]},
        "unread_notifications": unread,
    }
