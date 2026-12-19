from marshmallow import fields, validate

from app.models.productivity import (
    ACTIVITY_TYPES, GOAL_PRIORITIES, GOAL_STATUSES, GOAL_TYPES, NOTIFICATION_TYPES,
)
from app.schemas.base import BaseSchema, Str, date_order_validator


class GoalSchema(BaseSchema):
    title = Str(200, required=True)
    description = Str(5000)
    goal_type = fields.String(required=True, validate=validate.OneOf(GOAL_TYPES))
    category = Str(50)
    priority = fields.String(validate=validate.OneOf(GOAL_PRIORITIES))
    status = fields.String(validate=validate.OneOf(GOAL_STATUSES))
    progress = fields.Integer(validate=validate.Range(0, 100))
    start_date = fields.Date(allow_none=True)
    target_date = fields.Date(allow_none=True)
    completed_at = fields.DateTime(dump_only=True)
    _dates = date_order_validator("start_date", "target_date")


class ActivitySchema(BaseSchema):
    activity_date = fields.Date(required=True)
    activity_type = fields.String(required=True, validate=validate.OneOf(ACTIVITY_TYPES))
    title = Str(200, required=True)
    duration_minutes = fields.Integer(required=True, validate=validate.Range(1, 1440))
    subject_id = fields.Integer(allow_none=True)
    focus_rating = fields.Integer(allow_none=True, validate=validate.Range(1, 5))
    notes = Str(5000)


class NotificationSchema(BaseSchema):
    notification_type = fields.String(load_default="system", validate=validate.OneOf(NOTIFICATION_TYPES))
    title = Str(200, required=True)
    message = Str(2000, required=True)
    priority = fields.String(load_default="medium", validate=validate.OneOf(("low", "medium", "high")))
    due_at = fields.DateTime(allow_none=True)
    related_type = fields.String(dump_only=True)
    related_id = fields.Integer(dump_only=True)
    is_read = fields.Boolean(dump_only=True)
    read_at = fields.DateTime(dump_only=True)
