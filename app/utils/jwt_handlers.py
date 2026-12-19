"""JWT callbacks: revocation checks and consistent error bodies."""
from datetime import timezone

from app.extensions import db
from app.models import TokenBlocklist, User
from app.utils.responses import error


def register_jwt_handlers(jwt):
    @jwt.token_in_blocklist_loader
    def is_revoked(jwt_header, jwt_payload):
        jti = jwt_payload["jti"]
        if db.session.execute(
            db.select(TokenBlocklist.id).filter_by(jti=jti)
        ).scalar_one_or_none() is not None:
            return True
        user = db.session.get(User, int(jwt_payload["sub"]))
        if user is not None and user.tokens_valid_after is not None:
            valid_after = int(user.tokens_valid_after.replace(tzinfo=timezone.utc).timestamp())
            return int(jwt_payload.get("iat", 0)) < valid_after
        return False

    @jwt.user_lookup_loader
    def load_user(jwt_header, jwt_payload):
        return db.session.get(User, int(jwt_payload["sub"]))

    @jwt.user_lookup_error_loader
    def user_missing(jwt_header, jwt_payload):
        return error("User no longer exists", 401, "USER_NOT_FOUND")

    @jwt.expired_token_loader
    def expired(jwt_header, jwt_payload):
        return error("Token has expired", 401, "TOKEN_EXPIRED")

    @jwt.invalid_token_loader
    def invalid(reason):
        return error(f"Invalid token: {reason}", 401, "TOKEN_INVALID")

    @jwt.unauthorized_loader
    def missing(reason):
        return error("Authentication required", 401, "AUTH_REQUIRED")

    @jwt.revoked_token_loader
    def revoked(jwt_header, jwt_payload):
        return error("Token has been revoked", 401, "TOKEN_REVOKED")

    @jwt.needs_fresh_token_loader
    def needs_fresh(jwt_header, jwt_payload):
        return error("Fresh token required", 401, "FRESH_TOKEN_REQUIRED")
