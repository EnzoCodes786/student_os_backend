from app.extensions import db
from app.models.base import TimestampMixin, user_fk

DIFFICULTIES = ("easy", "medium", "hard")
REVISION_STATUSES = ("not_required", "pending", "revised", "mastered")


class DSAProblem(TimestampMixin, db.Model):
    __tablename__ = "dsa_problems"
    __table_args__ = (
        db.UniqueConstraint("user_id", "platform", "name", name="uq_dsa_user_platform_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    name = db.Column(db.String(200), nullable=False)
    platform = db.Column(db.String(50), nullable=False)
    url = db.Column(db.String(500))
    topic = db.Column(db.String(80), nullable=False, index=True)
    difficulty = db.Column(db.String(10), nullable=False)
    language = db.Column(db.String(30))
    solved_date = db.Column(db.Date, nullable=False, index=True)
    time_taken_minutes = db.Column(db.Integer)
    notes = db.Column(db.Text)
    revision_status = db.Column(db.String(20), nullable=False, default="pending")
    revision_count = db.Column(db.Integer, nullable=False, default=0)
    last_revised_on = db.Column(db.Date)

    revisions = db.relationship("DSARevision", back_populates="problem",
                                cascade="all, delete-orphan", passive_deletes=True,
                                order_by="DSARevision.revised_on")


class DSARevision(TimestampMixin, db.Model):
    __tablename__ = "dsa_revisions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    problem_id = db.Column(db.Integer, db.ForeignKey("dsa_problems.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    revised_on = db.Column(db.Date, nullable=False)
    time_taken_minutes = db.Column(db.Integer)
    solved_independently = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.Text)

    problem = db.relationship("DSAProblem", back_populates="revisions")
