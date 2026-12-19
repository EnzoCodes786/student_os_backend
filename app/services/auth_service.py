from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token, decode_token
from sqlalchemy import func, or_

from app.extensions import db
from app.models import TokenBlocklist, User
from app.utils.errors import APIError, Conflict, Unauthorized
from app.utils.helpers import utcnow


def register_user(data: dict) -> User:
    email = data["email"].lower()
    username = data["username"]
    exists = db.session.execute(
        db.select(User).where(or_(func.lower(User.email) == email,
                                  func.lower(User.username) == username.lower()))
    ).scalar_one_or_none()
    if exists:
        field = "email" if exists.email.lower() == email else "username"
        raise Conflict(f"A user with this {field} already exists", code="DUPLICATE_USER")
    password = data.pop("password")
    user = User(**{**data, "email": email})
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def authenticate(login: str, password: str) -> User:
    login = login.lower()
    user = db.session.execute(
        db.select(User).where(or_(func.lower(User.email) == login,
                                  func.lower(User.username) == login))
    ).scalar_one_or_none()
    # Same message for unknown user and bad password (no account enumeration).
    if user is None or not user.check_password(password):
        raise Unauthorized("Invalid credentials", code="INVALID_CREDENTIALS")
    if not user.is_active:
        raise APIError("Account is disabled", 403, "ACCOUNT_DISABLED")
    user.last_login_at = utcnow()
    db.session.commit()
    return user


def issue_tokens(user: User, fresh=True) -> dict:
    identity = str(user.id)
    return {
        "access_token": create_access_token(identity=identity, fresh=fresh),
        "refresh_token": create_refresh_token(identity=identity),
        "token_type": "Bearer",
    }


def revoke_token(payload: dict):
    if db.session.execute(db.select(TokenBlocklist.id).filter_by(jti=payload["jti"])).scalar():
        return
    db.session.add(TokenBlocklist(
        jti=payload["jti"],
        token_type=payload.get("type", "access"),
        user_id=int(payload["sub"]),
        expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc).replace(tzinfo=None)
        if payload.get("exp") else None,
    ))


def revoke_encoded_refresh(token: str, user_id: int):
    """Revoke a refresh token supplied in the logout body (if it belongs to this user)."""
    try:
        payload = decode_token(token, allow_expired=True)
    except Exception:  # noqa: BLE001
        raise APIError("Invalid refresh_token", 400, "TOKEN_INVALID")
    if payload.get("type") != "refresh" or int(payload["sub"]) != user_id:
        raise APIError("Invalid refresh_token", 400, "TOKEN_INVALID")
    revoke_token(payload)


def change_password(user: User, current: str, new: str):
    if not user.check_password(current):
        raise APIError("Current password is incorrect", 400, "INVALID_PASSWORD")
    if current == new:
        raise APIError("New password must differ from the current password", 400, "SAME_PASSWORD")
    user.set_password(new)
    user.tokens_valid_after = utcnow()  # invalidates all other sessions
    db.session.commit()


def purge_expired_tokens():
    db.session.execute(db.delete(TokenBlocklist).where(TokenBlocklist.expires_at < utcnow()))
    db.session.commit()
