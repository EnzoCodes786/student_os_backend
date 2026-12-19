from flask import Blueprint
from flask_jwt_extended import jwt_required
from sqlalchemy import func

from app.extensions import db
from app.models import Skill, SkillProgressLog
from app.models.career import SKILL_CATEGORIES
from app.schemas.career import SkillProgressSchema, SkillSchema
from app.services import career_service as svc
from app.utils.errors import Conflict
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, get_owned_or_404, load,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("skills", __name__, url_prefix="/api/skills")
bp.before_request(jwt_required()(lambda: None))
schema = SkillSchema()
log_schema = SkillProgressSchema()


def _out(s, logs=False):
    out = {**schema.dump(s), **svc.skill_out_extra(s)}
    if out["last_practiced"]:
        out["last_practiced"] = out["last_practiced"].isoformat()
    if logs:
        out["progress_logs"] = log_schema.dump(s.progress_logs, many=True)
    return out


def _unique(uid, name, exclude_id=None):
    stmt = db.select(Skill.id).where(Skill.user_id == uid, func.lower(Skill.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(Skill.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("Skill already exists", code="DUPLICATE_SKILL")


@bp.get("")
@doc(query={"category": "Filter by category", "sort": "e.g. -proficiency"})
def list_skills():
    """List skills."""
    stmt = db.select(Skill).filter_by(user_id=current_user_id())
    if (cat := choice_arg("category", SKILL_CATEGORIES)):
        stmt = stmt.filter_by(category=cat)
    stmt = apply_sorting(stmt, Skill, {"name", "proficiency", "category", "created_at", "target_proficiency"}, "name")
    return success([_out(s) for s in db.session.execute(stmt).scalars()])


@bp.post("")
@doc(body=SkillSchema)
def create_skill():
    """Add a skill."""
    uid = current_user_id()
    data = load(schema)
    _unique(uid, data["name"])
    s = Skill(user_id=uid, **data)
    db.session.add(s)
    db.session.commit()
    return created(_out(s))


@bp.get("/<int:skill_id>")
def get_skill(skill_id):
    """Get a skill with its learning log."""
    return success(_out(get_owned_or_404(Skill, skill_id), logs=True))


@bp.patch("/<int:skill_id>")
@doc(body=SkillSchema)
def update_skill(skill_id):
    """Update a skill."""
    s = get_owned_or_404(Skill, skill_id)
    data = load(schema, partial=True)
    if "name" in data:
        _unique(s.user_id, data["name"], s.id)
    apply_updates(s, data)
    db.session.commit()
    return success(_out(s), "Skill updated")


@bp.delete("/<int:skill_id>")
def delete_skill(skill_id):
    """Delete a skill."""
    db.session.delete(get_owned_or_404(Skill, skill_id))
    db.session.commit()
    return success(None, "Skill deleted")


@bp.post("/<int:skill_id>/progress")
@doc(body=SkillProgressSchema)
def log_progress(skill_id):
    """Record learning progress (hours, resource, new proficiency)."""
    s = get_owned_or_404(Skill, skill_id)
    data = load(log_schema)
    entry = SkillProgressLog(user_id=s.user_id, skill_id=s.id, **data)
    if entry.proficiency_after:
        s.proficiency = entry.proficiency_after
    db.session.add(entry)
    db.session.commit()
    return created({"log": log_schema.dump(entry), "skill": _out(s)})


@bp.get("/<int:skill_id>/progress")
def list_progress(skill_id):
    """Learning log of a skill."""
    return success(log_schema.dump(get_owned_or_404(Skill, skill_id).progress_logs, many=True))


@bp.delete("/progress/<int:log_id>")
def delete_progress(log_id):
    """Delete a learning log entry."""
    db.session.delete(get_owned_or_404(SkillProgressLog, log_id))
    db.session.commit()
    return success(None, "Progress entry deleted")


@bp.get("/gaps")
@doc(query={"role": "backend|frontend|fullstack|data_science|machine_learning|devops|sde"})
def gaps():
    """Skill gaps vs your own targets and (optionally) a target role."""
    role = choice_arg("role", tuple(svc.ROLE_SKILL_TEMPLATES))
    return success(svc.skill_gaps(current_user_id(), role))


@bp.get("/stats")
def stats():
    """Skill statistics."""
    return success(svc.skill_stats(current_user_id()))
