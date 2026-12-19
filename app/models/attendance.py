from app.extensions import db
from app.models.base import TimestampMixin, user_fk

ATTENDANCE_STATUSES = ("present", "absent", "cancelled")


class AttendanceRecord(TimestampMixin, db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = (
        db.UniqueConstraint("subject_id", "date", "period", name="uq_attendance_subject_date_period"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    date = db.Column(db.Date, nullable=False, index=True)
    period = db.Column(db.Integer, nullable=False, default=1)  # lecture slot within the day
    status = db.Column(db.String(10), nullable=False)
    note = db.Column(db.String(255))

    subject = db.relationship("Subject", back_populates="attendance_records")
