from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import Notification
from app.models.productivity import NOTIFICATION_TYPES
from app.schemas.productivity import NotificationSchema
from app.services import notification_service as svc
from app.utils.helpers import choice_arg, current_user_id, get_owned_or_404, load, paginate, utcnow
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")
bp.before_request(jwt_required()(lambda: None))
schema = NotificationSchema()


def _unread_count(uid):
    return db.session.execute(db.select(db.func.count(Notification.id)).filter_by(
        user_id=uid, is_read=False)).scalar()


@bp.get("")
@doc(query={"unread": "true = unread only", "type": "Notification type",
            "refresh": "true = generate reminders first", "page": "", "per_page": ""})
def list_notifications():
    """List notifications (newest first)."""
    uid = current_user_id()
    if request.args.get("refresh", "").lower() == "true":
        svc.generate_for_user(uid)
    stmt = db.select(Notification).filter_by(user_id=uid)
    if request.args.get("unread", "").lower() == "true":
        stmt = stmt.filter_by(is_read=False)
    if (t := choice_arg("type", NOTIFICATION_TYPES)):
        stmt = stmt.filter_by(notification_type=t)
    stmt = stmt.order_by(Notification.created_at.desc(), Notification.id.desc())
    items, meta = paginate(stmt, NotificationSchema(many=True))
    meta["unread_count"] = _unread_count(uid)
    return success(items, meta=meta)


@bp.post("")
@doc(body=NotificationSchema)
def create_notification():
    """Create a custom reminder."""
    n = Notification(user_id=current_user_id(), **load(schema))
    db.session.add(n)
    db.session.commit()
    return created(schema.dump(n))


@bp.post("/generate")
def generate():
    """Generate reminders (deadlines, interviews, academics, attendance, goals)."""
    new = svc.generate_for_user(current_user_id())
    return success({"created": len(new), "notifications": schema.dump(new, many=True)},
                   f"{len(new)} new notifications")


@bp.get("/unread-count")
def unread_count():
    """Number of unread notifications."""
    return success({"unread_count": _unread_count(current_user_id())})


@bp.patch("/<int:notification_id>/read")
def mark_read(notification_id):
    """Mark a notification as read."""
    n = get_owned_or_404(Notification, notification_id)
    if not n.is_read:
        n.is_read, n.read_at = True, utcnow()
        db.session.commit()
    return success(schema.dump(n))


@bp.patch("/<int:notification_id>/unread")
def mark_unread(notification_id):
    """Mark a notification as unread."""
    n = get_owned_or_404(Notification, notification_id)
    n.is_read, n.read_at = False, None
    db.session.commit()
    return success(schema.dump(n))


@bp.post("/read-all")
def read_all():
    """Mark all notifications as read."""
    uid = current_user_id()
    result = db.session.execute(db.update(Notification).filter_by(user_id=uid, is_read=False)
                                .values(is_read=True, read_at=utcnow()))
    db.session.commit()
    return success({"updated": result.rowcount})


@bp.delete("/<int:notification_id>")
def delete_notification(notification_id):
    """Delete a notification."""
    db.session.delete(get_owned_or_404(Notification, notification_id))
    db.session.commit()
    return success(None, "Notification deleted")


@bp.delete("/read")
def clear_read():
    """Delete all read notifications."""
    result = db.session.execute(db.delete(Notification).filter_by(user_id=current_user_id(), is_read=True))
    db.session.commit()
    return success({"deleted": result.rowcount})
