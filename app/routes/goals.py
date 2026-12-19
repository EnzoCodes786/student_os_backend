from flask import Blueprint
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import Goal
from app.models.productivity import GOAL_PRIORITIES, GOAL_STATUSES, GOAL_TYPES
from app.schemas.productivity import GoalSchema
from app.services import productivity_service as svc
from app.utils.errors import APIError
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, date_arg, get_owned_or_404, json_body,
    load, paginate,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("goals", __name__, url_prefix="/api/goals")
bp.before_request(jwt_required()(lambda: None))
schema = GoalSchema()


def _out(g):
    return {**schema.dump(g), "is_overdue": svc.is_overdue(g)}


@bp.get("")
@doc(query={"goal_type": "daily|weekly|long_term", "status": "", "priority": "",
            "due_before": "", "due_after": "", "overdue": "true", "sort": "", "page": "", "per_page": ""})
def list_goals():
    """List goals (filter, sort, paginate)."""
    from flask import request

    stmt = db.select(Goal).filter_by(user_id=current_user_id())
    for arg, choices in (("goal_type", GOAL_TYPES), ("status", GOAL_STATUSES), ("priority", GOAL_PRIORITIES)):
        if (v := choice_arg(arg, choices)):
            stmt = stmt.filter_by(**{arg: v})
    if (b := date_arg("due_before")):
        stmt = stmt.where(Goal.target_date <= b)
    if (a := date_arg("due_after")):
        stmt = stmt.where(Goal.target_date >= a)
    if request.args.get("overdue", "").lower() == "true":
        from datetime import date
        stmt = stmt.where(Goal.target_date < date.today(), Goal.status.in_(("pending", "in_progress")))
    stmt = apply_sorting(stmt, Goal, {"created_at", "target_date", "priority", "progress", "title", "status"})
    items, meta = paginate(stmt, GoalSchema(many=True))
    return success(items, meta=meta)


@bp.post("")
@doc(body=GoalSchema)
def create_goal():
    """Create a daily, weekly or long-term goal."""
    data = load(schema)
    g = Goal(user_id=current_user_id(), **data)
    g.progress = g.progress or 0
    g.status = g.status or "pending"
    svc.sync_goal_state(g, data)
    db.session.add(g)
    db.session.commit()
    return created(_out(g))


@bp.get("/<int:goal_id>")
def get_goal(goal_id):
    """Get a goal."""
    return success(_out(get_owned_or_404(Goal, goal_id)))


@bp.patch("/<int:goal_id>")
@doc(body=GoalSchema)
def update_goal(goal_id):
    """Update a goal (progress 100 auto-completes it)."""
    g = get_owned_or_404(Goal, goal_id)
    data = load(schema, partial=True)
    apply_updates(g, data)
    if g.start_date and g.target_date and g.target_date < g.start_date:
        raise APIError("target_date must be on or after start_date", 422, "VALIDATION_ERROR")
    svc.sync_goal_state(g, data)
    db.session.commit()
    return success(_out(g), "Goal updated")


@bp.post("/<int:goal_id>/complete")
def complete_goal(goal_id):
    """Mark a goal as completed."""
    g = get_owned_or_404(Goal, goal_id)
    g.status = "completed"
    svc.sync_goal_state(g, {"status": "completed"})
    db.session.commit()
    return success(_out(g), "Goal completed")


@bp.patch("/<int:goal_id>/progress")
def update_progress(goal_id):
    """Set goal progress: {"progress": 0-100}."""
    g = get_owned_or_404(Goal, goal_id)
    data = GoalSchema(only=("progress",)).load(json_body())
    if "progress" not in data:
        raise APIError("progress is required", 422, "VALIDATION_ERROR")
    g.progress = data["progress"]
    svc.sync_goal_state(g, data)
    db.session.commit()
    return success(_out(g), "Progress updated")


@bp.delete("/<int:goal_id>")
def delete_goal(goal_id):
    """Delete a goal."""
    db.session.delete(get_owned_or_404(Goal, goal_id))
    db.session.commit()
    return success(None, "Goal deleted")


@bp.get("/stats")
def stats():
    """Goal completion statistics by type."""
    return success(svc.goal_stats(current_user_id()))
