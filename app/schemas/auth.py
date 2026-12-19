import re

from marshmallow import ValidationError, fields, validate, validates

from app.schemas.base import BaseSchema, Str

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,50}$")


def validate_password(value):
    errors = []
    if len(value) < 8:
        errors.append("at least 8 characters")
    if len(value.encode("utf-8")) > 72:
        errors.append("at most 72 bytes")
    if not re.search(r"[A-Za-z]", value):
        errors.append("a letter")
    if not re.search(r"\d", value):
        errors.append("a digit")
    if errors:
        raise ValidationError("Password must contain " + ", ".join(errors) + ".")


class ProfileFields(BaseSchema):
    full_name = Str(120, min_len=1)
    college = Str(200)
    degree = Str(120)
    branch = Str(120)
    graduation_year = fields.Integer(allow_none=True, validate=validate.Range(1950, 2100))
    current_semester = fields.Integer(allow_none=True, validate=validate.Range(1, 16))
    bio = Str(2000)
    career_goal = Str(255)
    github_url = fields.URL(allow_none=True, validate=validate.Length(max=500))
    linkedin_url = fields.URL(allow_none=True, validate=validate.Length(max=500))


class RegisterSchema(ProfileFields):
    email = fields.Email(required=True, validate=validate.Length(max=255))
    username = fields.String(required=True)
    password = fields.String(required=True, load_only=True, validate=validate_password)
    full_name = Str(120, required=True)

    @validates("username")
    def check_username(self, value, **kwargs):
        if not USERNAME_RE.match(value):
            raise ValidationError("3-50 characters: letters, digits, '_', '.', '-'.")


class LoginSchema(BaseSchema):
    # Accept either email or username in "login".
    login = fields.String(required=True, validate=validate.Length(min=1, max=255))
    password = fields.String(required=True, load_only=True, validate=validate.Length(min=1, max=200))


class ChangePasswordSchema(BaseSchema):
    current_password = fields.String(required=True, load_only=True)
    new_password = fields.String(required=True, load_only=True, validate=validate_password)


class UserSchema(ProfileFields):
    email = fields.Email(dump_only=True)
    username = fields.String(dump_only=True)
    last_login_at = fields.DateTime(dump_only=True)
