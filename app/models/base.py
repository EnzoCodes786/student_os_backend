from app.extensions import db
from app.utils.helpers import utcnow


class TimestampMixin:
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


def user_fk():
    """Owner column present on every user-owned table (enables simple isolation checks)."""
    return db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                     nullable=False, index=True)
