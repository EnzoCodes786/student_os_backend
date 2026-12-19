from marshmallow import fields, validate

from app.models.attendance import ATTENDANCE_STATUSES
from app.schemas.base import BaseSchema, Str


class AttendanceSchema(BaseSchema):
    subject_id = fields.Integer(required=True)
    date = fields.Date(required=True)
    period = fields.Integer(load_default=1, validate=validate.Range(1, 20))
    status = fields.String(required=True, validate=validate.OneOf(ATTENDANCE_STATUSES))
    note = Str(255)


class AttendanceUpdateSchema(BaseSchema):
    status = fields.String(validate=validate.OneOf(ATTENDANCE_STATUSES))
    note = Str(255)
    period = fields.Integer(validate=validate.Range(1, 20))
    date = fields.Date()


class BulkEntrySchema(BaseSchema):
    subject_id = fields.Integer(required=True)
    period = fields.Integer(load_default=1, validate=validate.Range(1, 20))
    status = fields.String(required=True, validate=validate.OneOf(ATTENDANCE_STATUSES))
    note = Str(255)


class BulkAttendanceSchema(BaseSchema):
    """Mark several subjects for one day (upserts existing records)."""
    date = fields.Date(required=True)
    entries = fields.List(fields.Nested(BulkEntrySchema), required=True,
                          validate=validate.Length(min=1, max=50))
