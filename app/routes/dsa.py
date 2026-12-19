from flask import Blueprint, request
from flask_jwt_extended import jwt_required
from sqlalchemy import or_

from app.extensions import db
from app.models import DSAProblem, DSARevision
from app.models.dsa import DIFFICULTIES, REVISION_STATUSES
from app.schemas.dsa import DSAProblemSchema, DSARevisionSchema
from app.services import dsa_service as svc
from app.utils.errors import APIError, Conflict
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, date_arg, get_owned_or_404, int_arg,
    load, paginate,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("dsa", __name__, url_prefix="/api/dsa")
bp.before_request(jwt_required()(lambda: None))
schema = DSAProblemSchema()
rev_schema = DSARevisionSchema()
SORTABLE = {"solved_date", "created_at", "difficulty", "topic", "name", "time_taken_minutes", "platform"}


def _out(p):
    due = svc.next_revision_due(p)
    return {**schema.dump(p), "next_revision_due": due.isoformat() if due else None}


def _check_unique(uid, platform, name, exclude_id=None):
    stmt = db.select(DSAProblem.id).filter_by(user_id=uid, platform=platform, name=name)
    if exclude_id:
        stmt = stmt.where(DSAProblem.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("This problem is already logged for that platform", code="DUPLICATE_PROBLEM")


@bp.get("/problems")
@doc(query={"topic": "", "difficulty": "easy|medium|hard", "platform": "", "language": "",
            "revision_status": "", "q": "Search name/notes", "from": "", "to": "",
            "sort": "e.g. -solved_date", "page": "", "per_page": ""})
def list_problems():
    """List solved problems (filter, search, sort, paginate)."""
    stmt = db.select(DSAProblem).filter_by(user_id=current_user_id())
    if (topic := request.args.get("topic")):
        stmt = stmt.filter_by(topic=svc.normalize_topic(topic))
    if (difficulty := choice_arg("difficulty", DIFFICULTIES)):
        stmt = stmt.filter_by(difficulty=difficulty)
    if (rs := choice_arg("revision_status", REVISION_STATUSES)):
        stmt = stmt.filter_by(revision_status=rs)
    for f in ("platform", "language"):
        if request.args.get(f):
            stmt = stmt.where(getattr(DSAProblem, f).ilike(request.args[f]))
    if (q := request.args.get("q")):
        like = f"%{q}%"
        stmt = stmt.where(or_(DSAProblem.name.ilike(like), DSAProblem.notes.ilike(like)))
    if (start := date_arg("from")):
        stmt = stmt.where(DSAProblem.solved_date >= start)
    if (end := date_arg("to")):
        stmt = stmt.where(DSAProblem.solved_date <= end)
    stmt = apply_sorting(stmt, DSAProblem, SORTABLE, "-solved_date")
    items, meta = paginate(stmt, DSAProblemSchema(many=True))
    return success(items, meta=meta)


@bp.post("/problems")
@doc(body=DSAProblemSchema)
def create_problem():
    """Log a solved problem."""
    uid = current_user_id()
    data = load(schema)
    _check_unique(uid, data["platform"], data["name"])
    p = DSAProblem(user_id=uid, **data)
    db.session.add(p)
    db.session.commit()
    return created(_out(p))


@bp.get("/problems/<int:problem_id>")
def get_problem(problem_id):
    """Get a problem with its revision history."""
    p = get_owned_or_404(DSAProblem, problem_id)
    return success({**_out(p), "revisions": rev_schema.dump(p.revisions, many=True)})


@bp.patch("/problems/<int:problem_id>")
@doc(body=DSAProblemSchema)
def update_problem(problem_id):
    """Update a problem."""
    p = get_owned_or_404(DSAProblem, problem_id)
    data = load(schema, partial=True)
    _check_unique(p.user_id, data.get("platform", p.platform), data.get("name", p.name), p.id)
    apply_updates(p, data)
    db.session.commit()
    return success(_out(p), "Problem updated")


@bp.delete("/problems/<int:problem_id>")
def delete_problem(problem_id):
    """Delete a problem."""
    db.session.delete(get_owned_or_404(DSAProblem, problem_id))
    db.session.commit()
    return success(None, "Problem deleted")


@bp.post("/problems/<int:problem_id>/revisions")
@doc(body=DSARevisionSchema)
def add_revision(problem_id):
    """Record a revision of a problem (updates spaced-repetition schedule)."""
    p = get_owned_or_404(DSAProblem, problem_id)
    data = load(rev_schema)
    if data["revised_on"] < p.solved_date:
        raise APIError("revised_on cannot be before the solved date", 422, "VALIDATION_ERROR")
    mastered = data.pop("mark_mastered", False)
    rev = DSARevision(user_id=p.user_id, problem_id=p.id, **data)
    db.session.add(rev)
    p.revision_count += 1
    if not p.last_revised_on or rev.revised_on > p.last_revised_on:
        p.last_revised_on = rev.revised_on
    # Failing to solve independently resets the schedule to the first interval.
    if not rev.solved_independently:
        p.revision_count = 0
        p.revision_status = "pending"
    else:
        p.revision_status = "mastered" if mastered else "revised"
    db.session.commit()
    return created({"revision": rev_schema.dump(rev), "problem": _out(p)})


@bp.get("/problems/<int:problem_id>/revisions")
def list_revisions(problem_id):
    """Revision history of a problem."""
    p = get_owned_or_404(DSAProblem, problem_id)
    return success(rev_schema.dump(p.revisions, many=True))


@bp.delete("/revisions/<int:revision_id>")
def delete_revision(revision_id):
    """Delete a revision entry."""
    rev = get_owned_or_404(DSARevision, revision_id)
    p = rev.problem
    db.session.delete(rev)
    db.session.flush()
    p.revision_count = max(0, p.revision_count - 1)
    remaining = [r.revised_on for r in p.revisions if r.id != revision_id]
    p.last_revised_on = max(remaining) if remaining else None
    db.session.commit()
    return success(None, "Revision deleted")


@bp.get("/revisions/due")
def revisions_due():
    """Problems due for revision (spaced repetition: 3, 7, 14, 30, 60 days)."""
    return success([{**_out(p), "due_on": due.isoformat()} for p, due in svc.due_revisions(current_user_id())])


@bp.get("/stats")
def stats():
    """Overall DSA statistics, solved count and streaks."""
    return success(svc.overview(current_user_id()))


@bp.get("/stats/topics")
def topic_stats():
    """Topic-wise progress."""
    uid = current_user_id()
    return success({"topics": svc.topic_stats(uid), **svc.weak_topics(uid)})


@bp.get("/stats/difficulty")
def difficulty_stats():
    """Difficulty-wise statistics."""
    return success(svc.difficulty_stats(current_user_id()))


@bp.get("/stats/activity")
@doc(query={"days": "Daily window (default 30)", "weeks": "Weekly window (default 12)"})
def activity():
    """Daily and weekly activity series."""
    uid = current_user_id()
    return success({"daily": svc.daily_activity(uid, int_arg("days", 30, 1, 366)),
                    "weekly": svc.weekly_activity(uid, int_arg("weeks", 12, 1, 104))})


@bp.get("/stats/streak")
def streak():
    """Current and longest practice streak."""
    return success(svc.streaks(svc.activity_dates(current_user_id())))
