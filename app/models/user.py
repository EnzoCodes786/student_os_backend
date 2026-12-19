from app.extensions import bcrypt, db
from app.models.base import TimestampMixin
from app.utils.helpers import utcnow


class User(TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    college = db.Column(db.String(200))
    degree = db.Column(db.String(120))
    branch = db.Column(db.String(120))
    graduation_year = db.Column(db.Integer)
    current_semester = db.Column(db.Integer)
    bio = db.Column(db.Text)
    career_goal = db.Column(db.String(255))
    github_url = db.Column(db.String(500))
    linkedin_url = db.Column(db.String(500))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(db.DateTime)
    # Tokens issued before this moment are rejected (set on password change).
    tokens_valid_after = db.Column(db.DateTime)

    # All user-owned data is deleted with the user.
    _cascade = dict(cascade="all, delete-orphan", passive_deletes=True)
    semesters = db.relationship("Semester", back_populates="user", **_cascade)
    attendance_records = db.relationship("AttendanceRecord", **_cascade)
    dsa_problems = db.relationship("DSAProblem", **_cascade)
    internships = db.relationship("Internship", **_cascade)
    projects = db.relationship("Project", **_cascade)
    skills = db.relationship("Skill", **_cascade)
    goals = db.relationship("Goal", **_cascade)
    activities = db.relationship("ActivityLog", **_cascade)
    interviews = db.relationship("Interview", **_cascade)
    notifications = db.relationship("Notification", **_cascade)
    chat_messages = db.relationship("AIChatMessage", **_cascade)

    def set_password(self, password: str):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password: str) -> bool:
        try:
            return bcrypt.check_password_hash(self.password_hash, password)
        except ValueError:
            return False


class TokenBlocklist(db.Model):
    """Revoked JWTs (by jti). Checked on every protected request."""
    __tablename__ = "token_blocklist"

    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(64), nullable=False, unique=True, index=True)
    token_type = db.Column(db.String(10), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
