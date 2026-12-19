from flask import Blueprint
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import AttendanceRecord, Subject
from app.schemas.attendance import AttendanceSchema, AttendanceUpdateSchema, BulkAttendanceSchema
from app.services import attendance_service as svc
from app.utils.errors import Conflict
from app.utils.helpers import (
    apply_sorting, apply_updates, choice_arg, current_user_id, date_arg, float_arg,
    get_owned_or_404, int_arg, load, paginate,
)
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("attendance", __name__, url_prefix="/api/attendance")
bp.before_request(jwt_required()(lambda: None))
schema = AttendanceSchema()
STATUS_QUERY = {"status": "present|absent|cancelled"}


def _duplicate_check(user_id, subject_id, date, period, exclude_id=None):
    stmt = db.select(AttendanceRecord.id).filter_by(user_id=user_id, subject_id=subject_id,
                                                    date=date, period=period)
    if exclude_id:
        stmt = stmt.where(AttendanceRecord.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("Attendance already recorded for this subject, date and period",
                       code="DUPLICATE_ATTENDANCE")


@bp.get("/records")
@doc(query={"subject_id": "Filter by subject", "status": "present|absent|cancelled",
            "from": "Start date", "to": "End date", "sort": "date|-date", "page": "", "per_page": ""})
def list_records():
    """List attendance records (filterable, paginated)."""
    uid = current_user_id()
    stmt = db.select(AttendanceRecord).filter_by(user_id=uid)
    subject_id = int_arg("subject_id", None)
    if subject_id:
        stmt = stmt.filter_by(subject_id=subject_id)
    status = choice_arg("status", ("present", "absent", "cancelled"))
    if status:
        stmt = stmt.filter_by(status=status)
    if (start := date_arg("from")):
        stmt = stmt.where(AttendanceRecord.date >= start)
    if (end := date_arg("to")):
        stmt = stmt.where(AttendanceRecord.date <= end)
    stmt = apply_sorting(stmt, AttendanceRecord, {"date", "created_at", "status"}, "-date")
    items, meta = paginate(stmt, AttendanceSchema(many=True))
    return success(items, meta=meta)


@bp.post("/records")
@doc(body=AttendanceSchema)
def create_record():
    """Record attendance for one class (present / absent / cancelled)."""
    uid = current_user_id()
    data = load(schema)
    get_owned_or_404(Subject, data["subject_id"], uid)
    _duplicate_check(uid, data["subject_id"], data["date"], data["period"])
    rec = AttendanceRecord(user_id=uid, **data)
    db.session.add(rec)
    db.session.commit()
    return created(schema.dump(rec))


@bp.post("/records/bulk")
@doc(body=BulkAttendanceSchema)
def bulk_mark():
    """Mark attendance for multiple subjects on one date (creates or updates)."""
    uid = current_user_id()
    data = load(BulkAttendanceSchema())
    results = []
    for entry in data["entries"]:
        get_owned_or_404(Subject, entry["subject_id"], uid)
        rec = db.session.execute(db.select(AttendanceRecord).filter_by(
            user_id=uid, subject_id=entry["subject_id"], date=data["date"], period=entry["period"])
        ).scalar_one_or_none()
        if rec:
            rec.status, rec.note = entry["status"], entry.get("note", rec.note)
        else:
            rec = AttendanceRecord(user_id=uid, date=data["date"], **entry)
            db.session.add(rec)
        results.append(rec)
    db.session.commit()
    return success(schema.dump(results, many=True), f"{len(results)} records saved")


@bp.get("/records/<int:record_id>")
def get_record(record_id):
    """Get an attendance record."""
    return success(schema.dump(get_owned_or_404(AttendanceRecord, record_id)))


@bp.patch("/records/<int:record_id>")
@doc(body=AttendanceUpdateSchema)
def update_record(record_id):
    """Update an attendance record (e.g. mark a class as cancelled)."""
    rec = get_owned_or_404(AttendanceRecord, record_id)
    data = load(AttendanceUpdateSchema(), partial=True)
    _duplicate_check(rec.user_id, rec.subject_id, data.get("date", rec.date),
                     data.get("period", rec.period), exclude_id=rec.id)
    apply_updates(rec, data)
    db.session.commit()
    return success(schema.dump(rec), "Attendance updated")


@bp.delete("/records/<int:record_id>")
def delete_record(record_id):
    """Delete an attendance record."""
    db.session.delete(get_owned_or_404(AttendanceRecord, record_id))
    db.session.commit()
    return success(None, "Attendance record deleted")


@bp.get("/summary")
@doc(query={"semester_id": "Defaults to all semesters", "target": "Target % (default 75)",
            "from": "Start date", "to": "End date"})
def summary():
    """Overall and subject-wise attendance with classes needed to reach target."""
    target = float_arg("target", None, 0, 100)
    return success(svc.overview(current_user_id(), int_arg("semester_id", None), target,
                                date_arg("from"), date_arg("to")))


@bp.get("/subjects/<int:subject_id>")
@doc(query={"target": "Target % (defaults to subject target or 75)"})
def subject_summary(subject_id):
    """Attendance summary for one subject."""
    subject = get_owned_or_404(Subject, subject_id)
    return success(svc.subject_summary(subject, float_arg("target", None, 0, 100)))


@bp.get("/trends")
@doc(query={"period": "day|week|month", "subject_id": "Optional subject", "from": "", "to": ""})
def trends():
    """Attendance trend series."""
    subject_id = int_arg("subject_id", None)
    if subject_id:
        get_owned_or_404(Subject, subject_id)
    return success(svc.trends(current_user_id(), choice_arg("period", ("day", "week", "month"), "week"),
                              subject_id, date_arg("from"), date_arg("to")))


@bp.get("/analytics")
@doc(query={"semester_id": "Optional semester"})
def analytics():
    """Attendance analytics: weekday patterns, absence streaks, best/worst subjects."""
    return success(svc.analytics(current_user_id(), int_arg("semester_id", None)))
