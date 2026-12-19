from flask import Blueprint
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import ActivityLog, Subject
from app.models.productivity import ACTIVITY_TYPES
from app.schemas.productivity import ActivitySchema
from app.services import productivity_service as svc
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, date_arg, get_owned_or_404, int_arg,
    load, paginate,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("productivity", __name__, url_prefix="/api/productivity")
bp.before_request(jwt_required()(lambda: None))
schema = ActivitySchema()


def _check_subject(data, uid):
    if data.get("subject_id"):
        get_owned_or_404(Subject, data["subject_id"], uid)


@bp.get("/activities")
@doc(query={"activity_type": "", "from": "", "to": "", "subject_id": "", "sort": "", "page": "", "per_page": ""})
def list_activities():
    """List daily activity logs."""
    stmt = db.select(ActivityLog).filter_by(user_id=current_user_id())
    if (t := choice_arg("activity_type", ACTIVITY_TYPES)):
        stmt = stmt.filter_by(activity_type=t)
    if (sid := int_arg("subject_id", None)):
        stmt = stmt.filter_by(subject_id=sid)
    if (s := date_arg("from")):
        stmt = stmt.where(ActivityLog.activity_date >= s)
    if (e := date_arg("to")):
        stmt = stmt.where(ActivityLog.activity_date <= e)
    stmt = apply_sorting(stmt, ActivityLog, {"activity_date", "duration_minutes", "created_at"}, "-activity_date")
    items, meta = paginate(stmt, ActivitySchema(many=True))
    return success(items, meta=meta)


@bp.post("/activities")
@doc(body=ActivitySchema)
def create_activity():
    """Log an activity / study session."""
    uid = current_user_id()
    data = load(schema)
    _check_subject(data, uid)
    a = ActivityLog(user_id=uid, **data)
    db.session.add(a)
    db.session.commit()
    return created(schema.dump(a))


@bp.get("/activities/<int:activity_id>")
def get_activity(activity_id):
    """Get an activity."""
    return success(schema.dump(get_owned_or_404(ActivityLog, activity_id)))


@bp.patch("/activities/<int:activity_id>")
@doc(body=ActivitySchema)
def update_activity(activity_id):
    """Update an activity."""
    a = get_owned_or_404(ActivityLog, activity_id)
    data = load(schema, partial=True)
    _check_subject(data, a.user_id)
    apply_updates(a, data)
    db.session.commit()
    return success(schema.dump(a), "Activity updated")


@bp.delete("/activities/<int:activity_id>")
def delete_activity(activity_id):
    """Delete an activity."""
    db.session.delete(get_owned_or_404(ActivityLog, activity_id))
    db.session.commit()
    return success(None, "Activity deleted")


@bp.get("/study-hours")
@doc(query={"days": "Window size (default 30)", "study_only": "true = only study/revision/reading/exam_prep"})
def study_hours():
    """Daily study hours series."""
    from flask import request

    return success(svc.study_hours(current_user_id(), int_arg("days", 30, 1, 366),
                                   study_only=request.args.get("study_only", "").lower() == "true"))


@bp.get("/stats")
@doc(query={"days": "Window size (default 30)"})
def stats():
    """Productivity statistics: hours, consistency, patterns, change vs previous period."""
    uid = current_user_id()
    return success({**svc.productivity_stats(uid, int_arg("days", 30, 1, 366)),
                    "goals": svc.goal_stats(uid)["overall"]})
