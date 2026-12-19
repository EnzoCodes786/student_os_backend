from marshmallow import ValidationError, fields, post_load, validate, validates

from app.models.career import (
    INTERNSHIP_STATUSES, INTERNSHIP_TYPES, INTERVIEW_RESULTS, INTERVIEW_ROUND_TYPES,
    PROJECT_STATUSES, SKILL_CATEGORIES,
)
from app.schemas.base import BaseSchema, Str, date_order_validator

URL = lambda: fields.URL(allow_none=True, validate=validate.Length(max=500))  # noqa: E731


class InternshipSchema(BaseSchema):
    company = Str(150, required=True)
    role = Str(150, required=True)
    internship_type = fields.String(validate=validate.OneOf(INTERNSHIP_TYPES))
    location = Str(150)
    stipend = fields.Float(allow_none=True, validate=validate.Range(min=0))
    currency = fields.String(validate=validate.Regexp(r"^[A-Z]{3}$", error="3-letter ISO code"))
    duration_months = fields.Integer(allow_none=True, validate=validate.Range(1, 36))
    application_date = fields.Date(allow_none=True)
    deadline = fields.Date(allow_none=True)
    application_url = URL()
    status = fields.String(validate=validate.OneOf(INTERNSHIP_STATUSES))
    notes = Str(5000)


class InternshipStatusSchema(BaseSchema):
    status = fields.String(required=True, validate=validate.OneOf(INTERNSHIP_STATUSES))


class InterviewSchema(BaseSchema):
    internship_id = fields.Integer(allow_none=True)
    company = Str(150, required=True)
    position = Str(150, required=True)
    interview_date = fields.DateTime(required=True)
    round_name = Str(100, required=True)
    round_type = fields.String(validate=validate.OneOf(INTERVIEW_ROUND_TYPES))
    mode = fields.String(validate=validate.OneOf(("online", "offline")))
    questions_asked = fields.List(fields.String(validate=validate.Length(min=1, max=2000)),
                                  validate=validate.Length(max=100))
    preparation_notes = Str(10000)
    result = fields.String(validate=validate.OneOf(INTERVIEW_RESULTS))
    feedback = Str(10000)

    @post_load
    def naive_utc(self, data, **kwargs):
        dt = data.get("interview_date")
        if dt is not None and dt.tzinfo is not None:
            from datetime import timezone
            data["interview_date"] = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return data


class MilestoneSchema(BaseSchema):
    project_id = fields.Integer(dump_only=True)
    title = Str(150, required=True)
    description = Str(5000)
    due_date = fields.Date(allow_none=True)
    is_completed = fields.Boolean()
    completed_at = fields.DateTime(dump_only=True)


class ProjectSchema(BaseSchema):
    title = Str(150, required=True)
    description = Str(10000)
    tech_stack = fields.List(fields.String(validate=validate.Length(min=1, max=50)),
                             validate=validate.Length(max=50))
    status = fields.String(validate=validate.OneOf(PROJECT_STATUSES))
    start_date = fields.Date(allow_none=True)
    end_date = fields.Date(allow_none=True)
    github_url = URL()
    deployment_url = URL()
    manual_progress = fields.Integer(allow_none=True, validate=validate.Range(0, 100))
    _dates = date_order_validator("start_date", "end_date")

    @validates("tech_stack")
    def dedupe(self, value, **kwargs):
        if len({v.lower() for v in value}) != len(value):
            raise ValidationError("Duplicate technologies in tech_stack.")


class SkillSchema(BaseSchema):
    name = Str(80, required=True)
    category = fields.String(validate=validate.OneOf(SKILL_CATEGORIES))
    proficiency = fields.Integer(validate=validate.Range(1, 5))
    target_proficiency = fields.Integer(validate=validate.Range(1, 5))
    notes = Str(5000)


class SkillProgressSchema(BaseSchema):
    skill_id = fields.Integer(dump_only=True)
    log_date = fields.Date(required=True)
    hours_spent = fields.Float(load_default=0, validate=validate.Range(0, 24))
    proficiency_after = fields.Integer(allow_none=True, validate=validate.Range(1, 5))
    resource = Str(255)
    note = Str(5000)
