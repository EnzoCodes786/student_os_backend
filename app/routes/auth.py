from flask import Blueprint
from flask_jwt_extended import current_user, get_jwt, jwt_required

from app.extensions import db, limiter
from app.schemas.auth import ChangePasswordSchema, LoginSchema, ProfileFields, RegisterSchema, UserSchema
from app.services import auth_service
from app.utils.helpers import json_body, load
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
user_schema = UserSchema()


@bp.post("/register")
@limiter.limit("10 per minute")
@doc(body=RegisterSchema)
def register():
    """Register a new student account."""
    data = load(RegisterSchema())
    user = auth_service.register_user(data)
    return created({"user": user_schema.dump(user), **auth_service.issue_tokens(user)},
                   "Registration successful")


@bp.post("/login")
@limiter.limit("10 per minute")
@doc(body=LoginSchema)
def login():
    """Log in with email or username; returns access and refresh tokens."""
    data = load(LoginSchema())
    user = auth_service.authenticate(data["login"], data["password"])
    return success({"user": user_schema.dump(user), **auth_service.issue_tokens(user)},
                   "Login successful")


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    """Exchange a refresh token for a new access token (refresh token is rotated)."""
    auth_service.revoke_token(get_jwt())  # rotate: old refresh token can't be reused
    tokens = auth_service.issue_tokens(current_user, fresh=False)
    db.session.commit()
    return success(tokens, "Token refreshed")


@bp.post("/logout")
@jwt_required()
def logout():
    """Revoke the current access token (and optionally a refresh_token in the body)."""
    auth_service.revoke_token(get_jwt())
    from flask import request

    body = request.get_json(silent=True) or {}
    if isinstance(body, dict) and body.get("refresh_token"):
        auth_service.revoke_encoded_refresh(body["refresh_token"], current_user.id)
    db.session.commit()
    return success(None, "Logged out")


@bp.get("/me")
@jwt_required()
def me():
    """Get the authenticated user's profile."""
    return success(user_schema.dump(current_user))


@bp.patch("/me")
@jwt_required()
@doc(body=ProfileFields)
def update_me():
    """Update profile fields."""
    data = ProfileFields().load(json_body(), partial=True)
    for key, value in data.items():
        setattr(current_user, key, value)
    db.session.commit()
    return success(user_schema.dump(current_user), "Profile updated")


@bp.post("/change-password")
@jwt_required(fresh=False)
@limiter.limit("5 per minute")
@doc(body=ChangePasswordSchema)
def change_password():
    """Change password; revokes the token used for this request."""
    data = load(ChangePasswordSchema())
    auth_service.change_password(current_user, data["current_password"], data["new_password"])
    auth_service.revoke_token(get_jwt())
    db.session.commit()
    return success(None, "Password changed. Please log in again.")


@bp.delete("/me")
@jwt_required()
def delete_account():
    """Delete the account and all associated data."""
    db.session.delete(current_user)
    db.session.commit()
    return success(None, "Account deleted")
