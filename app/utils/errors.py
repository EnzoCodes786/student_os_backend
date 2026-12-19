"""Application exceptions and global error handlers."""
import logging

from flask import request
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from app.extensions import db
from app.utils.responses import error

log = logging.getLogger(__name__)


class APIError(Exception):
    status = 400
    code = "BAD_REQUEST"

    def __init__(self, message, status=None, code=None, errors=None):
        super().__init__(message)
        self.message = message
        if status:
            self.status = status
        if code:
            self.code = code
        self.errors = errors


class NotFound(APIError):
    status = 404
    code = "NOT_FOUND"


class Conflict(APIError):
    status = 409
    code = "CONFLICT"


class Unauthorized(APIError):
    status = 401
    code = "UNAUTHORIZED"


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def handle_api_error(exc):
        return error(exc.message, exc.status, exc.code, exc.errors)

    @app.errorhandler(ValidationError)
    def handle_validation(exc):
        return error("Validation failed", 422, "VALIDATION_ERROR", exc.messages)

    @app.errorhandler(IntegrityError)
    def handle_integrity(exc):
        db.session.rollback()
        log.info("Integrity error on %s: %s", request.path, exc.orig)
        return error("Resource conflicts with an existing record", 409, "CONFLICT")

    @app.errorhandler(HTTPException)
    def handle_http(exc):
        code = {
            400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE", 415: "UNSUPPORTED_MEDIA_TYPE",
            429: "RATE_LIMITED",
        }.get(exc.code, "HTTP_ERROR")
        message = exc.description if exc.code != 404 else "Resource not found"
        if exc.code == 429:
            message = f"Rate limit exceeded: {exc.description}"
        return error(message, exc.code, code)

    @app.errorhandler(Exception)
    def handle_unexpected(exc):  # pragma: no cover - safety net
        db.session.rollback()
        log.exception("Unhandled error on %s", request.path)
        return error("Internal server error", 500, "INTERNAL_ERROR")
