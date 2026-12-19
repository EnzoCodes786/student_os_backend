from datetime import date

from marshmallow import ValidationError, fields, post_load, validate

from app.models.dsa import DIFFICULTIES, REVISION_STATUSES
from app.schemas.base import BaseSchema, Str


def not_future(value):
    if value and value > date.today():
        raise ValidationError("Date cannot be in the future.")


class DSAProblemSchema(BaseSchema):
    name = Str(200, required=True)
    platform = Str(50, required=True)
    url = fields.URL(allow_none=True, validate=validate.Length(max=500))
    topic = Str(80, required=True)
    difficulty = fields.String(required=True, validate=validate.OneOf(DIFFICULTIES))
    language = Str(30)
    solved_date = fields.Date(required=True, validate=not_future)
    time_taken_minutes = fields.Integer(allow_none=True, validate=validate.Range(1, 1440))
    notes = Str(5000)
    revision_status = fields.String(validate=validate.OneOf(REVISION_STATUSES))
    revision_count = fields.Integer(dump_only=True)
    last_revised_on = fields.Date(dump_only=True)

    @post_load
    def normalize(self, data, **kwargs):
        from app.services.dsa_service import normalize_topic

        if data.get("topic"):
            data["topic"] = normalize_topic(data["topic"])
        if data.get("difficulty"):
            data["difficulty"] = data["difficulty"].lower()
        return data


class DSARevisionSchema(BaseSchema):
    problem_id = fields.Integer(dump_only=True)
    revised_on = fields.Date(load_default=date.today, validate=not_future)
    time_taken_minutes = fields.Integer(allow_none=True, validate=validate.Range(1, 1440))
    solved_independently = fields.Boolean(load_default=True)
    notes = Str(5000)
    mark_mastered = fields.Boolean(load_only=True, load_default=False)
