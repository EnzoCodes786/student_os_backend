from flask import Blueprint
from flask_jwt_extended import jwt_required

from app.services import (
    academic_service, attendance_service, career_service, dsa_service, productivity_service,
)
from app.services.dashboard_service import build_dashboard
from app.utils.helpers import current_user_id
from app.utils.responses import success

bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")
bp.before_request(jwt_required()(lambda: None))


@bp.get("")
def dashboard():
    """Centralised dashboard across all modules."""
    return success(build_dashboard(current_user_id()))


@bp.get("/analytics")
def analytics():
    """Detailed analytics from every module in one call."""
    uid = current_user_id()
    return success({
        "academics": {"cgpa": academic_service.cgpa_summary(uid),
                      "semesters": academic_service.semester_performance(uid),
                      "subjects": academic_service.subject_performance(uid)},
        "attendance": attendance_service.analytics(uid, attendance_service.current_semester_id(uid)),
        "dsa": {"overview": dsa_service.overview(uid), "topics": dsa_service.topic_stats(uid),
                **dsa_service.weak_topics(uid)},
        "internships": career_service.internship_stats(uid),
        "interviews": career_service.interview_stats(uid),
        "projects": career_service.project_stats(uid),
        "skills": career_service.skill_stats(uid),
        "productivity": productivity_service.productivity_stats(uid, 30),
        "goals": productivity_service.goal_stats(uid),
    })
