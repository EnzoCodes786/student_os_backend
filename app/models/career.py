"""Internships, interviews, projects and skills."""
from app.extensions import db
from app.models.base import TimestampMixin, user_fk

INTERNSHIP_STATUSES = ("saved", "applied", "shortlisted", "interview", "rejected", "selected")
INTERNSHIP_TYPES = ("remote", "onsite", "hybrid")
INTERVIEW_ROUND_TYPES = ("online_assessment", "technical", "hr", "managerial", "system_design",
                         "group_discussion", "other")
INTERVIEW_RESULTS = ("pending", "passed", "failed", "on_hold", "cancelled")
PROJECT_STATUSES = ("planning", "in_progress", "on_hold", "completed", "archived")
SKILL_CATEGORIES = ("language", "framework", "database", "devops", "cloud", "tool",
                    "core_cs", "data_science", "soft_skill", "other")


class Internship(TimestampMixin, db.Model):
    __tablename__ = "internships"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    company = db.Column(db.String(150), nullable=False, index=True)
    role = db.Column(db.String(150), nullable=False)
    internship_type = db.Column(db.String(10), nullable=False, default="onsite")
    location = db.Column(db.String(150))
    stipend = db.Column(db.Float)
    currency = db.Column(db.String(3), nullable=False, default="INR")
    duration_months = db.Column(db.Integer)
    application_date = db.Column(db.Date)
    deadline = db.Column(db.Date, index=True)
    application_url = db.Column(db.String(500))
    status = db.Column(db.String(15), nullable=False, default="saved", index=True)
    notes = db.Column(db.Text)

    interviews = db.relationship("Interview", back_populates="internship")
    status_history = db.relationship("InternshipStatusChange", cascade="all, delete-orphan",
                                     passive_deletes=True, order_by="InternshipStatusChange.id")


class InternshipStatusChange(db.Model):
    __tablename__ = "internship_status_changes"

    id = db.Column(db.Integer, primary_key=True)
    internship_id = db.Column(db.Integer, db.ForeignKey("internships.id", ondelete="CASCADE"),
                              nullable=False, index=True)
    from_status = db.Column(db.String(15))
    to_status = db.Column(db.String(15), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False)


class Interview(TimestampMixin, db.Model):
    __tablename__ = "interviews"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    internship_id = db.Column(db.Integer, db.ForeignKey("internships.id", ondelete="SET NULL"),
                              index=True)
    company = db.Column(db.String(150), nullable=False)
    position = db.Column(db.String(150), nullable=False)
    interview_date = db.Column(db.DateTime, nullable=False, index=True)
    round_name = db.Column(db.String(100), nullable=False)
    round_type = db.Column(db.String(20), nullable=False, default="technical")
    mode = db.Column(db.String(10), nullable=False, default="online")  # online/offline
    questions_asked = db.Column(db.JSON, nullable=False, default=list)
    preparation_notes = db.Column(db.Text)
    result = db.Column(db.String(10), nullable=False, default="pending")
    feedback = db.Column(db.Text)

    internship = db.relationship("Internship", back_populates="interviews")


class Project(TimestampMixin, db.Model):
    __tablename__ = "projects"
    __table_args__ = (db.UniqueConstraint("user_id", "title", name="uq_project_user_title"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    tech_stack = db.Column(db.JSON, nullable=False, default=list)
    status = db.Column(db.String(15), nullable=False, default="planning", index=True)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    github_url = db.Column(db.String(500))
    deployment_url = db.Column(db.String(500))
    manual_progress = db.Column(db.Integer)  # used only when no milestones exist

    milestones = db.relationship("Milestone", back_populates="project",
                                 cascade="all, delete-orphan", passive_deletes=True,
                                 order_by="Milestone.id")
    history = db.relationship("ProjectHistory", cascade="all, delete-orphan",
                              passive_deletes=True, order_by="ProjectHistory.id.desc()")


class Milestone(TimestampMixin, db.Model):
    __tablename__ = "milestones"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    due_date = db.Column(db.Date)
    is_completed = db.Column(db.Boolean, nullable=False, default=False)
    completed_at = db.Column(db.DateTime)

    project = db.relationship("Project", back_populates="milestones")


class ProjectHistory(db.Model):
    __tablename__ = "project_history"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    action = db.Column(db.String(50), nullable=False)
    details = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, nullable=False)


class Skill(TimestampMixin, db.Model):
    __tablename__ = "skills"
    __table_args__ = (db.UniqueConstraint("user_id", "name", name="uq_skill_user_name"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    name = db.Column(db.String(80), nullable=False)
    category = db.Column(db.String(20), nullable=False, default="other", index=True)
    proficiency = db.Column(db.Integer, nullable=False, default=1)  # 1 (beginner) .. 5 (expert)
    target_proficiency = db.Column(db.Integer, nullable=False, default=3)
    notes = db.Column(db.Text)

    progress_logs = db.relationship("SkillProgressLog", back_populates="skill",
                                    cascade="all, delete-orphan", passive_deletes=True,
                                    order_by="SkillProgressLog.log_date")


class SkillProgressLog(TimestampMixin, db.Model):
    __tablename__ = "skill_progress_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = user_fk()
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"),
                         nullable=False, index=True)
    log_date = db.Column(db.Date, nullable=False)
    hours_spent = db.Column(db.Float, nullable=False, default=0)
    proficiency_after = db.Column(db.Integer)
    resource = db.Column(db.String(255))
    note = db.Column(db.Text)

    skill = db.relationship("Skill", back_populates="progress_logs")
