from flask import Blueprint, request
from flask_jwt_extended import jwt_required
from sqlalchemy import or_

from app.extensions import db
from app.models import Milestone, Project
from app.models.career import PROJECT_STATUSES
from app.schemas.career import MilestoneSchema, ProjectSchema
from app.services import career_service as svc
from app.utils.errors import APIError, Conflict
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, get_owned_or_404, int_arg, load,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("projects", __name__, url_prefix="/api/projects")
bp.before_request(jwt_required()(lambda: None))
schema = ProjectSchema()
ms_schema = MilestoneSchema()


def _out(p, full=False):
    out = {**schema.dump(p), "progress": svc.project_progress(p)}
    if full:
        out["milestones"] = ms_schema.dump(p.milestones, many=True)
    return out


def _unique_title(uid, title, exclude_id=None):
    stmt = db.select(Project.id).filter_by(user_id=uid, title=title)
    if exclude_id:
        stmt = stmt.where(Project.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("You already have a project with this title", code="DUPLICATE_PROJECT")


@bp.get("")
@doc(query={"status": "", "tech": "Filter by technology", "q": "Search", "sort": "", "page": "", "per_page": ""})
def list_projects():
    """List projects with progress."""
    stmt = db.select(Project).filter_by(user_id=current_user_id())
    if (status := choice_arg("status", PROJECT_STATUSES)):
        stmt = stmt.filter_by(status=status)
    if (q := request.args.get("q")):
        stmt = stmt.where(or_(Project.title.ilike(f"%{q}%"), Project.description.ilike(f"%{q}%")))
    stmt = apply_sorting(stmt, Project, {"created_at", "updated_at", "title", "start_date", "status"})
    tech = request.args.get("tech", "").lower()
    if tech:  # JSON list filtering done in Python for SQLite/PostgreSQL portability
        projects = [p for p in db.session.execute(stmt).scalars()
                    if tech in [t.lower() for t in p.tech_stack or []]]
        return success([_out(p) for p in projects], meta={"total": len(projects)})
    page = db.paginate(stmt, page=int_arg("page", 1, 1), per_page=int_arg("per_page", 20, 1, 100),
                       error_out=False)
    return success([_out(p) for p in page.items],
                   meta={"page": page.page, "per_page": page.per_page, "total": page.total, "pages": page.pages})


@bp.post("")
@doc(body=ProjectSchema)
def create_project():
    """Create a project."""
    uid = current_user_id()
    data = load(schema)
    _unique_title(uid, data["title"])
    p = Project(user_id=uid, **data)
    p.tech_stack = p.tech_stack or []
    p.status = p.status or "planning"
    db.session.add(p)
    db.session.flush()
    svc.log_project(p, "created", {"title": p.title, "status": p.status})
    db.session.commit()
    return created(_out(p, True))


@bp.get("/<int:project_id>")
def get_project(project_id):
    """Get a project with milestones and progress."""
    return success(_out(get_owned_or_404(Project, project_id), True))


@bp.patch("/<int:project_id>")
@doc(body=ProjectSchema)
def update_project(project_id):
    """Update project details or status (changes are recorded in history)."""
    p = get_owned_or_404(Project, project_id)
    data = load(schema, partial=True)
    if "title" in data:
        _unique_title(p.user_id, data["title"], p.id)
    changes = svc.diff_changes(p, data)
    apply_updates(p, data)
    if p.start_date and p.end_date and p.end_date < p.start_date:
        raise APIError("end_date must be on or after start_date", 422, "VALIDATION_ERROR")
    if changes:
        svc.log_project(p, "status_changed" if "status" in changes else "updated", changes)
    db.session.commit()
    return success(_out(p, True), "Project updated")


@bp.delete("/<int:project_id>")
def delete_project(project_id):
    """Delete a project."""
    db.session.delete(get_owned_or_404(Project, project_id))
    db.session.commit()
    return success(None, "Project deleted")


@bp.get("/<int:project_id>/history")
def project_history(project_id):
    """Project change history."""
    p = get_owned_or_404(Project, project_id)
    return success([{"id": h.id, "action": h.action, "details": h.details,
                     "created_at": h.created_at.isoformat()} for h in p.history])


@bp.post("/<int:project_id>/milestones")
@doc(body=MilestoneSchema)
def add_milestone(project_id):
    """Add a milestone."""
    p = get_owned_or_404(Project, project_id)
    data = load(ms_schema)
    completed = data.pop("is_completed", False)
    m = Milestone(user_id=p.user_id, project_id=p.id, **data)
    svc.toggle_milestone(m, completed)
    db.session.add(m)
    db.session.flush()
    svc.log_project(p, "milestone_added", {"milestone_id": m.id, "title": m.title})
    db.session.commit()
    return created({"milestone": ms_schema.dump(m), "progress": svc.project_progress(p)})


@bp.patch("/milestones/<int:milestone_id>")
@doc(body=MilestoneSchema)
def update_milestone(milestone_id):
    """Update or complete a milestone."""
    m = get_owned_or_404(Milestone, milestone_id)
    data = load(ms_schema, partial=True)
    if "is_completed" in data:
        was = m.is_completed
        svc.toggle_milestone(m, data.pop("is_completed"))
        if was != m.is_completed:
            svc.log_project(m.project, "milestone_completed" if m.is_completed else "milestone_reopened",
                            {"milestone_id": m.id, "title": m.title})
    apply_updates(m, data)
    db.session.commit()
    return success({"milestone": ms_schema.dump(m), "progress": svc.project_progress(m.project)})


@bp.delete("/milestones/<int:milestone_id>")
def delete_milestone(milestone_id):
    """Delete a milestone."""
    m = get_owned_or_404(Milestone, milestone_id)
    project = m.project
    svc.log_project(project, "milestone_deleted", {"milestone_id": m.id, "title": m.title})
    db.session.delete(m)
    db.session.commit()
    db.session.refresh(project)
    return success({"progress": svc.project_progress(project)}, "Milestone deleted")


@bp.get("/stats")
def stats():
    """Project portfolio statistics."""
    return success(svc.project_stats(current_user_id()))
