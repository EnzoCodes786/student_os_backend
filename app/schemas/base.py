from marshmallow import RAISE, Schema, ValidationError, fields, pre_load, validates_schema


class BaseSchema(Schema):
    """Rejects unknown fields and trims surrounding whitespace in string inputs."""

    class Meta:
        unknown = RAISE
        ordered = True

    id = fields.Integer(dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)

    @pre_load
    def strip_strings(self, data, **kwargs):
        if isinstance(data, dict):
            return {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}
        return data


def Str(max_len=None, required=False, allow_none=None, min_len=None, **kw):
    """String field helper with length validation."""
    from marshmallow import validate

    validators = []
    if max_len or min_len:
        validators.append(validate.Length(min=min_len if min_len is not None else (1 if required else None),
                                          max=max_len))
    if allow_none is None:
        allow_none = not required
    return fields.String(required=required, allow_none=allow_none, validate=validators, **kw)


def date_order_validator(start_field, end_field):
    """Schema-level validator ensuring end >= start when both are given."""

    @validates_schema
    def _validate(self, data, **kwargs):
        start, end = data.get(start_field), data.get(end_field)
        if start and end and end < start:
            raise ValidationError(f"{end_field} must be on or after {start_field}", end_field)

    return _validate
