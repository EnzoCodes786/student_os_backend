from flask import Blueprint, current_app
from flask_jwt_extended import current_user, jwt_required
from marshmallow import fields, validate

from app.ai import client, service
from app.extensions import db, limiter
from app.models import AIChatMessage
from app.schemas.base import BaseSchema
from app.utils.helpers import int_arg, json_body, load
from app.utils.openapi import doc
from app.utils.responses import success

bp = Blueprint("ai", __name__, url_prefix="/api/ai")
bp.before_request(jwt_required()(lambda: None))
ai_limit = limiter.limit(lambda: current_app.config["AI_RATE_LIMIT"])


class ChatSchema(BaseSchema):
    message = fields.String(required=True, validate=validate.Length(min=1, max=4000))


class CareerSchema(BaseSchema):
    target_role = fields.String(allow_none=True, validate=validate.Length(max=100))


class ProjectReviewSchema(BaseSchema):
    project_id = fields.Integer(allow_none=True)
    description = fields.String(allow_none=True, validate=validate.Length(min=10, max=4000))


def _optional_body(schema):
    from flask import request

    if not request.data:
        return {}
    return schema.load(json_body())


@bp.get("/status")
def status():
    """Whether AI features are configured."""
    configured = client.is_configured()
    return success({"configured": configured, "model": current_app.config["GEMINI_MODEL"],
                    "message": None if configured else client.AINotConfigured().message})


@bp.post("/career")
@ai_limit
@doc(body=CareerSchema)
def career():
    """AI Career Assistant: career paths, missing skills, preparation areas."""
    data = _optional_body(CareerSchema())
    return success(service.career(current_user, data.get("target_role")))


@bp.post("/dsa")
@ai_limit
def dsa():
    """AI DSA Assistant: weak topics, strategies and a practice plan."""
    return success(service.dsa(current_user))


@bp.post("/academic")
@ai_limit
def academic():
    """AI Academic Assistant: weak subjects, trends, study improvements."""
    return success(service.academic(current_user))


@bp.post("/attendance")
@ai_limit
def attendance():
    """AI Attendance Assistant: pattern explanation and suggestions."""
    return success(service.attendance(current_user))


@bp.post("/project")
@ai_limit
@doc(body=ProjectReviewSchema)
def project():
    """AI Project Assistant: review one project, an idea, or the whole portfolio."""
    data = _optional_body(ProjectReviewSchema())
    return success(service.project(current_user, data.get("project_id"), data.get("description")))


@bp.post("/productivity")
@ai_limit
def productivity():
    """AI Productivity Assistant: patterns and realistic improvements."""
    return success(service.productivity(current_user))


@bp.post("/chat")
@ai_limit
@doc(body=ChatSchema)
def chat():
    """Context-aware chat using the student's relevant data."""
    data = load(ChatSchema())
    return success(service.chat(current_user, data["message"]))


@bp.get("/chat/history")
@doc(query={"limit": "Max messages (default 50)"})
def chat_history():
    """Chat history (oldest first)."""
    limit = int_arg("limit", 50, 1, 200)
    rows = db.session.execute(db.select(AIChatMessage).filter_by(user_id=current_user.id)
                              .order_by(AIChatMessage.id.desc()).limit(limit)).scalars().all()
    return success([{"id": m.id, "role": m.role, "content": m.content,
                     "created_at": m.created_at.isoformat()} for m in reversed(rows)])


@bp.delete("/chat/history")
def clear_history():
    """Clear chat history."""
    db.session.execute(db.delete(AIChatMessage).filter_by(user_id=current_user.id))
    db.session.commit()
    return success(None, "Chat history cleared")
