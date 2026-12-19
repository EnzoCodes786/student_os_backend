from marshmallow import ValidationError, fields, validate, validates_schema

from app.models.academic import ASSESSMENT_TYPES
from app.schemas.base import BaseSchema, Str, date_order_validator

NonNeg = validate.Range(min=0)


class SemesterSchema(BaseSchema):
    number = fields.Integer(required=True, validate=validate.Range(1, 16))
    name = Str(100)
    academic_year = Str(20)
    start_date = fields.Date(allow_none=True)
    end_date = fields.Date(allow_none=True)
    is_current = fields.Boolean()
    _dates = date_order_validator("start_date", "end_date")


class SubjectSchema(BaseSchema):
    semester_id = fields.Integer(dump_only=True)
    name = Str(150, required=True)
    code = Str(30)
    credits = fields.Float(required=True, validate=validate.Range(0, 30))
    subject_type = fields.String(validate=validate.OneOf(("theory", "lab", "elective", "project")))
    faculty = Str(120)
    internal_marks = fields.Float(allow_none=True, validate=NonNeg)
    internal_max = fields.Float(validate=validate.Range(min=0, max=1000))
    external_marks = fields.Float(allow_none=True, validate=NonNeg)
    external_max = fields.Float(validate=validate.Range(min=0, max=1000))
    grade_point = fields.Float(allow_none=True, validate=validate.Range(0, 10))
    attendance_target = fields.Float(allow_none=True, validate=validate.Range(0, 100))

    @validates_schema
    def marks_within_max(self, data, **kwargs):
        # Only checks values present in this payload; the service re-checks the merged record.
        for part in ("internal", "external"):
            marks, mx = data.get(f"{part}_marks"), data.get(f"{part}_max")
            if marks is not None and mx is not None and marks > mx:
                raise ValidationError(f"{part}_marks cannot exceed {part}_max", f"{part}_marks")


class AssessmentSchema(BaseSchema):
    subject_id = fields.Integer(dump_only=True)
    name = Str(120, required=True)
    assessment_type = fields.String(validate=validate.OneOf(ASSESSMENT_TYPES))
    marks_obtained = fields.Float(allow_none=True, validate=NonNeg)
    max_marks = fields.Float(required=True, validate=validate.Range(min=0, min_inclusive=False, max=1000))
    assessment_date = fields.Date(allow_none=True)
    notes = Str(2000)

    @validates_schema
    def marks_within_max(self, data, **kwargs):
        m, mx = data.get("marks_obtained"), data.get("max_marks")
        if m is not None and mx is not None and m > mx:
            raise ValidationError("marks_obtained cannot exceed max_marks", "marks_obtained")
