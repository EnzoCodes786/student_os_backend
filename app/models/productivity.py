"""Goals, activity tracking, notifications and AI chat history."""
from app.extensions import db
from app.models.base import TimestampMixin, user_fk
from app.utils.helpers import utcnow

GOAL_TYPES = ("daily", "weekly", "long_term")
GOAL_STATUSES = ("pending", "in_progress", "completed", "abandoned")
GOAL_PRIORITIES = ("low", "medium", "high")
ACTIVITY_TYPES = ("study", "coding", "project", "reading", "revision", "exam_prep", "other")
NOTIFICATION_TYPES = ("internship_deadline", "interview", "academic", "attendance", "goal", "system")


class Goal(TimestampMixin, db.Model):
    __tablename__ = "goals"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    goal_type = db.Column(db.String(10), nullable=False, index=True)
    category = db.Column(db.String(50))
    priority = db.Column(db.String(10), nullable=False, default="medium")
    status = db.Column(db.String(15), nullable=False, default="pending", index=True)
    progress = db.Column(db.Integer, nullable=False, default=0)  # 0..100
    start_date = db.Column(db.Date)
    target_date = db.Column(db.Date, index=True)
    completed_at = db.Column(db.DateTime)


class ActivityLog(TimestampMixin, db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    activity_date = db.Column(db.Date, nullable=False, index=True)
    activity_type = db.Column(db.String(15), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="SET NULL"))
    focus_rating = db.Column(db.Integer)  # optional 1..5 self-rating
    notes = db.Column(db.Text)


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        db.UniqueConstraint("user_id", "dedupe_key", name="uq_notification_user_dedupe"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    notification_type = db.Column(db.String(25), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(10), nullable=False, default="medium")
    related_type = db.Column(db.String(30))
    related_id = db.Column(db.Integer)
    dedupe_key = db.Column(db.String(120))  # prevents duplicate auto-generated reminders
    due_at = db.Column(db.DateTime)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    read_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class AIChatMessage(db.Model):
    __tablename__ = "ai_chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    role = db.Column(db.String(10), nullable=False)  # user / model
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
