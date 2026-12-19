from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import Internship, Interview
from app.models.career import INTERVIEW_RESULTS, INTERVIEW_ROUND_TYPES
from app.schemas.career import InterviewSchema
from app.services import career_service as svc
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, get_owned_or_404, json_body, load,
    paginate, utcnow,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("interviews", __name__, url_prefix="/api/interviews")
bp.before_request(jwt_required()(lambda: None))
schema = InterviewSchema()


def _check_internship(data, uid):
    if data.get("internship_id"):
        get_owned_or_404(Internship, data["internship_id"], uid)


@bp.get("")
@doc(query={"company": "", "result": "pending|passed|failed|on_hold|cancelled",
            "round_type": "", "upcoming": "true to show future interviews only",
            "sort": "e.g. interview_date", "page": "", "per_page": ""})
def list_interviews():
    """List interviews (filter, sort, paginate)."""
    stmt = db.select(Interview).filter_by(user_id=current_user_id())
    if (company := request.args.get("company")):
        stmt = stmt.where(Interview.company.ilike(f"%{company}%"))
    if (result := choice_arg("result", INTERVIEW_RESULTS)):
        stmt = stmt.filter_by(result=result)
    if (rt := choice_arg("round_type", INTERVIEW_ROUND_TYPES)):
        stmt = stmt.filter_by(round_type=rt)
    if request.args.get("upcoming", "").lower() == "true":
        stmt = stmt.where(Interview.interview_date >= utcnow())
    stmt = apply_sorting(stmt, Interview, {"interview_date", "company", "created_at", "result"},
                         "-interview_date")
    items, meta = paginate(stmt, InterviewSchema(many=True))
    return success(items, meta=meta)


@bp.post("")
@doc(body=InterviewSchema)
def create_interview():
    """Log an interview round."""
    uid = current_user_id()
    data = load(schema)
    _check_internship(data, uid)
    iv = Interview(user_id=uid, **data)
    if iv.internship_id:  # move linked application to "interview" stage
        app_ = db.session.get(Internship, iv.internship_id)
        if app_.status in ("saved", "applied", "shortlisted"):
            old, app_.status = app_.status, "interview"
            svc.record_status_change(app_, old)
    db.session.add(iv)
    db.session.commit()
    return created(schema.dump(iv))


@bp.get("/<int:interview_id>")
def get_interview(interview_id):
    """Get an interview."""
    return success(schema.dump(get_owned_or_404(Interview, interview_id)))


@bp.patch("/<int:interview_id>")
@doc(body=InterviewSchema)
def update_interview(interview_id):
    """Update an interview (result, feedback, questions...)."""
    iv = get_owned_or_404(Interview, interview_id)
    data = load(schema, partial=True)
    _check_internship(data, iv.user_id)
    apply_updates(iv, data)
    db.session.commit()
    return success(schema.dump(iv), "Interview updated")


@bp.post("/<int:interview_id>/questions")
def add_questions(interview_id):
    """Append questions asked: {"questions": ["..."]}."""
    iv = get_owned_or_404(Interview, interview_id)
    data = InterviewSchema(only=("questions_asked",)).load(
        {"questions_asked": json_body().get("questions", [])})
    iv.questions_asked = list(iv.questions_asked or []) + data["questions_asked"]
    db.session.commit()
    return success(schema.dump(iv), "Questions added")


@bp.delete("/<int:interview_id>")
def delete_interview(interview_id):
    """Delete an interview."""
    db.session.delete(get_owned_or_404(Interview, interview_id))
    db.session.commit()
    return success(None, "Interview deleted")


@bp.get("/stats")
def stats():
    """Interview statistics and upcoming interviews."""
    return success(svc.interview_stats(current_user_id()))
