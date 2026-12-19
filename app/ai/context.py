"""Builds the *minimal*, user-scoped data context sent to Gemini.

All numbers are computed in Python by the analytics services; Gemini only interprets them.
Personally identifying data (email, username, URLs) is never included, and free-text
fields are truncated.
"""
from datetime import date, timedelta

from app.extensions import db
from app.models import ActivityLog, DSAProblem, Interview, Project, Skill, User
from app.services import (
    academic_service, attendance_service, career_service, dsa_service, productivity_service,
)


def _clip(text, n=300):
    if not text:
        return None
    return text if len(text) <= n else text[:n] + "..."


def profile(user: User) -> dict:
    return {k: v for k, v in {
        "degree": user.degree, "branch": user.branch, "current_semester": user.current_semester,
        "graduation_year": user.graduation_year, "career_goal": user.career_goal,
        "bio": _clip(user.bio, 300),
    }.items() if v is not None}


def academic(uid) -> dict:
    perf = academic_service.subject_performance(uid)
    return {
        "cgpa": academic_service.cgpa_summary(uid),
        "semester_trend": academic_service.semester_performance(uid),
        "subjects": perf["subjects"][-40:],
        "weak_subjects": perf["weak_subjects"],
        "grade_distribution": perf["grade_distribution"],
        "grading_scale": "10-point: O=10(>=90%), A+=9, A=8, B+=7, B=6, C=5, P=4, F=0(<40%)",
    }


def attendance(uid) -> dict:
    sem = attendance_service.current_semester_id(uid)
    data = attendance_service.analytics(uid, sem)
    data["subjects"] = attendance_service.overview(uid, sem)["subjects"]
    return data


def dsa(uid) -> dict:
    recent = db.session.execute(db.select(DSAProblem).filter_by(user_id=uid)
                                .order_by(DSAProblem.solved_date.desc()).limit(15)).scalars()
    return {
        "overview": dsa_service.overview(uid),
        "topics": dsa_service.topic_stats(uid),
        **dsa_service.weak_topics(uid),
        "weekly_activity": dsa_service.weekly_activity(uid, 8),
        "recent_problems": [{"name": p.name, "topic": p.topic, "difficulty": p.difficulty,
                             "time_taken_minutes": p.time_taken_minutes,
                             "solved_date": p.solved_date.isoformat()} for p in recent],
    }


def skills(uid) -> dict:
    items = db.session.execute(db.select(Skill).filter_by(user_id=uid)).scalars().all()
    return {
        "skills": [{"name": s.name, "category": s.category, "proficiency": s.proficiency,
                    "target": s.target_proficiency} for s in items],
        "stats": career_service.skill_stats(uid),
        "proficiency_scale": "1=beginner .. 5=expert",
    }


def _project_dict(p: Project, detailed=False) -> dict:
    out = {"title": p.title, "status": p.status, "tech_stack": p.tech_stack,
           "has_github": bool(p.github_url), "is_deployed": bool(p.deployment_url),
           "progress": career_service.project_progress(p)["completion_percentage"],
           "description": _clip(p.description, 1500 if detailed else 250)}
    if detailed:
        out["milestones"] = [{"title": m.title, "completed": m.is_completed,
                              "due_date": m.due_date.isoformat() if m.due_date else None}
                             for m in p.milestones]
    return out


def projects(uid) -> dict:
    items = db.session.execute(db.select(Project).filter_by(user_id=uid)
                               .order_by(Project.updated_at.desc()).limit(15)).scalars()
    return {"projects": [_project_dict(p) for p in items], "stats": career_service.project_stats(uid)}


def single_project(p: Project) -> dict:
    return _project_dict(p, detailed=True)


def career(uid) -> dict:
    interviews = db.session.execute(db.select(Interview).filter_by(user_id=uid)
                                    .order_by(Interview.interview_date.desc()).limit(10)).scalars()
    return {
        "skills": skills(uid),
        "projects": projects(uid),
        "skill_gaps": career_service.skill_gaps(uid)["target_gaps"],
        "internships": {k: v for k, v in career_service.internship_stats(uid).items()
                        if k not in ("upcoming_deadlines",)},
        "recent_interviews": [{"company": i.company, "position": i.position, "round": i.round_name,
                               "round_type": i.round_type, "result": i.result,
                               "feedback": _clip(i.feedback, 200)} for i in interviews],
        "dsa_summary": {k: v for k, v in dsa_service.overview(uid).items()
                        if k in ("total_solved", "topics_covered", "core_topic_coverage", "current_streak")},
        "cgpa": academic_service.cgpa_summary(uid)["cgpa"],
    }


def productivity(uid) -> dict:
    since = date.today() - timedelta(days=13)
    acts = db.session.execute(db.select(ActivityLog).filter_by(user_id=uid)
                              .where(ActivityLog.activity_date >= since)
                              .order_by(ActivityLog.activity_date)).scalars()
    return {
        "last_30_days": productivity_service.productivity_stats(uid, 30),
        "last_7_days": productivity_service.productivity_stats(uid, 7),
        "goals": productivity_service.goal_stats(uid),
        "recent_activities": [{"date": a.activity_date.isoformat(), "type": a.activity_type,
                               "title": a.title, "minutes": a.duration_minutes,
                               "focus": a.focus_rating} for a in acts],
    }


def interviews_ctx(uid) -> dict:
    items = db.session.execute(db.select(Interview).filter_by(user_id=uid)
                               .order_by(Interview.interview_date.desc()).limit(10)).scalars()
    return {"stats": career_service.interview_stats(uid),
            "recent": [{"company": i.company, "position": i.position, "round": i.round_name,
                        "result": i.result, "questions": (i.questions_asked or [])[:10],
                        "feedback": _clip(i.feedback, 300)} for i in items]}


# Keyword routing for the context-aware chat: only relevant sections are shared.
CHAT_SECTIONS = {
    "academics": (("cgpa", "sgpa", "grade", "marks", "exam", "subject", "semester", "academic",
                   "gpa", "study", "result", "backlog"), academic),
    "attendance": (("attendance", "absent", "present", "bunk", "skip", "class", "lecture"), attendance),
    "dsa": (("dsa", "leetcode", "coding", "problem", "algorithm", "data structure", "streak",
             "codeforces", "topic", "dp", "graph", "array"), dsa),
    "skills": (("skill", "learn", "technology", "proficien", "gap"), skills),
    "projects": (("project", "portfolio", "github", "deploy", "milestone", "build"), projects),
    "internships": (("internship", "application", "apply", "applied", "stipend", "deadline", "job",
                     "offer", "company"), lambda uid: career_service.internship_stats(uid)),
    "interviews": (("interview", "round", "hr", "question"), interviews_ctx),
    "productivity": (("productiv", "goal", "hours", "time", "focus", "routine", "schedule",
                      "habit", "plan"), productivity),
}


def chat_context(user: User, message: str) -> tuple[dict, list]:
    text = message.lower()
    chosen = [name for name, (keys, _) in CHAT_SECTIONS.items() if any(k in text for k in keys)]
    if not chosen:  # general question: share a compact overview only
        from app.services.dashboard_service import build_dashboard

        return {"profile": profile(user), "overview": build_dashboard(user.id)}, ["overview"]
    ctx = {"profile": profile(user)}
    for name in chosen[:4]:
        ctx[name] = CHAT_SECTIONS[name][1](user.id)
    return ctx, chosen[:4]
