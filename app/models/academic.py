from app.extensions import db
from app.models.base import TimestampMixin, user_fk

ASSESSMENT_TYPES = ("quiz", "assignment", "midterm", "lab", "presentation", "project", "other")


class Semester(TimestampMixin, db.Model):
    __tablename__ = "semesters"
    __table_args__ = (db.UniqueConstraint("user_id", "number", name="uq_semester_user_number"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    number = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(100))
    academic_year = db.Column(db.String(20))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    is_current = db.Column(db.Boolean, nullable=False, default=False)

    user = db.relationship("User", back_populates="semesters")
    subjects = db.relationship("Subject", back_populates="semester",
                               cascade="all, delete-orphan", passive_deletes=True,
                               order_by="Subject.id")


class Subject(TimestampMixin, db.Model):
    __tablename__ = "subjects"
    __table_args__ = (
        db.UniqueConstraint("semester_id", "name", name="uq_subject_semester_name"),
        db.CheckConstraint("credits >= 0", name="credits_non_negative"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    semester_id = db.Column(db.Integer, db.ForeignKey("semesters.id", ondelete="CASCADE"),
                            nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    code = db.Column(db.String(30))
    credits = db.Column(db.Float, nullable=False)
    subject_type = db.Column(db.String(20), nullable=False, default="theory")  # theory/lab/elective
    faculty = db.Column(db.String(120))
    # Marks. internal_marks may be left null and derived from assessments.
    internal_marks = db.Column(db.Float)
    internal_max = db.Column(db.Float, nullable=False, default=40)
    external_marks = db.Column(db.Float)
    external_max = db.Column(db.Float, nullable=False, default=60)
    # Optional official grade point (overrides computed one, e.g. relative grading).
    grade_point = db.Column(db.Float)
    attendance_target = db.Column(db.Float)

    semester = db.relationship("Semester", back_populates="subjects")
    assessments = db.relationship("Assessment", back_populates="subject",
                                  cascade="all, delete-orphan", passive_deletes=True,
                                  order_by="Assessment.id")
    attendance_records = db.relationship("AttendanceRecord", back_populates="subject",
                                         cascade="all, delete-orphan", passive_deletes=True)


class Assessment(TimestampMixin, db.Model):
    """Internal assessment component (quiz, midterm, assignment ...)."""
    __tablename__ = "assessments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    assessment_type = db.Column(db.String(20), nullable=False, default="other")
    marks_obtained = db.Column(db.Float)
    max_marks = db.Column(db.Float, nullable=False)
    assessment_date = db.Column(db.Date)
    notes = db.Column(db.Text)

    subject = db.relationship("Subject", back_populates="assessments")
