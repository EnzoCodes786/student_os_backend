from flask import Blueprint, request
from flask_jwt_extended import jwt_required
from sqlalchemy import or_

from app.extensions import db
from app.models import Internship
from app.models.career import INTERNSHIP_STATUSES, INTERNSHIP_TYPES
from app.schemas.career import InternshipSchema, InternshipStatusSchema
from app.services import career_service as svc
from app.utils.errors import APIError
from app.utils.helpers import (
    apply_sorting, apply_updates, current_user_id, date_arg, float_arg, get_owned_or_404, load,
    paginate,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("internships", __name__, url_prefix="/api/internships")
bp.before_request(jwt_required()(lambda: None))
schema = InternshipSchema()
SORTABLE = {"created_at", "company", "role", "stipend", "application_date", "deadline", "status"}


def _out(i):
    return {**schema.dump(i), "status_history": [
        {"from": h.from_status, "to": h.to_status, "changed_at": h.changed_at.isoformat()}
        for h in i.status_history]}


def _validate_dates(i):
    if i.application_date and i.deadline and i.deadline < i.application_date and i.status == "saved":
        raise APIError("deadline cannot be before application_date", 422, "VALIDATION_ERROR")


@bp.get("")
@doc(query={"status": "Comma-separated statuses", "type": "remote|onsite|hybrid", "company": "",
            "q": "Search company/role/notes", "min_stipend": "", "deadline_before": "",
            "deadline_after": "", "sort": "e.g. deadline or -stipend", "page": "", "per_page": ""})
def list_internships():
    """List internship applications (filter, search, sort, paginate)."""
    stmt = db.select(Internship).filter_by(user_id=current_user_id())
    if (statuses := request.args.get("status")):
        wanted = [s.strip() for s in statuses.split(",") if s.strip()]
        bad = [s for s in wanted if s not in INTERNSHIP_STATUSES]
        if bad:
            raise APIError(f"Invalid status: {', '.join(bad)}", 400, "INVALID_QUERY")
        stmt = stmt.where(Internship.status.in_(wanted))
    if (itype := request.args.get("type")):
        if itype not in INTERNSHIP_TYPES:
            raise APIError("Invalid type", 400, "INVALID_QUERY")
        stmt = stmt.filter_by(internship_type=itype)
    if (company := request.args.get("company")):
        stmt = stmt.where(Internship.company.ilike(f"%{company}%"))
    if (q := request.args.get("q")):
        like = f"%{q}%"
        stmt = stmt.where(or_(Internship.company.ilike(like), Internship.role.ilike(like),
                              Internship.notes.ilike(like)))
    if (ms := float_arg("min_stipend", None, 0)) is not None:
        stmt = stmt.where(Internship.stipend >= ms)
    if (before := date_arg("deadline_before")):
        stmt = stmt.where(Internship.deadline <= before)
    if (after := date_arg("deadline_after")):
        stmt = stmt.where(Internship.deadline >= after)
    stmt = apply_sorting(stmt, Internship, SORTABLE)
    items, meta = paginate(stmt, InternshipSchema(many=True))
    return success(items, meta=meta)


@bp.post("")
@doc(body=InternshipSchema)
def create_internship():
    """Track a new internship application."""
    i = Internship(user_id=current_user_id(), **load(schema))
    i.status = i.status or "saved"
    _validate_dates(i)
    db.session.add(i)
    db.session.flush()
    svc.record_status_change(i, None)
    db.session.commit()
    return created(_out(i))


@bp.get("/<int:internship_id>")
def get_internship(internship_id):
    """Get an internship application with status history."""
    return success(_out(get_owned_or_404(Internship, internship_id)))


@bp.patch("/<int:internship_id>")
@doc(body=InternshipSchema)
def update_internship(internship_id):
    """Update an internship application."""
    i = get_owned_or_404(Internship, internship_id)
    old = i.status
    apply_updates(i, load(schema, partial=True))
    _validate_dates(i)
    if i.status != old:
        svc.record_status_change(i, old)
    db.session.commit()
    return success(_out(i), "Internship updated")


@bp.patch("/<int:internship_id>/status")
@doc(body=InternshipStatusSchema)
def update_status(internship_id):
    """Change application status (logged in status history)."""
    i = get_owned_or_404(Internship, internship_id)
    new = load(InternshipStatusSchema())["status"]
    if new != i.status:
        old, i.status = i.status, new
        if new == "applied" and not i.application_date:
            from datetime import date
            i.application_date = date.today()
        svc.record_status_change(i, old)
    db.session.commit()
    return success(_out(i), "Status updated")


@bp.delete("/<int:internship_id>")
def delete_internship(internship_id):
    """Delete an internship application."""
    db.session.delete(get_owned_or_404(Internship, internship_id))
    db.session.commit()
    return success(None, "Internship deleted")


@bp.get("/stats")
def stats():
    """Application statistics: funnel, rates, stipends, deadlines."""
    return success(svc.internship_stats(current_user_id()))
