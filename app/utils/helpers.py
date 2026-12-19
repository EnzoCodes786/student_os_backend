"""Request helpers: ownership checks, JSON loading, pagination, sorting, dates."""
from datetime import date, datetime, timezone

from flask import current_app, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import asc, desc

from app.extensions import db
from app.utils.errors import APIError, NotFound


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today():
    return date.today()


def current_user_id() -> int:
    return int(get_jwt_identity())


def get_owned_or_404(model, obj_id, user_id=None, name=None):
    """Fetch a record only if it belongs to the current user (else 404, never 403,
    so the existence of other users' records is not leaked)."""
    user_id = user_id or current_user_id()
    obj = db.session.execute(
        db.select(model).filter_by(id=obj_id, user_id=user_id)
    ).scalar_one_or_none()
    if obj is None:
        raise NotFound(f"{name or model.__name__} not found")
    return obj


def json_body():
    data = request.get_json(silent=True)
    if data is None:
        raise APIError("Request body must be a JSON object", 400, "INVALID_JSON")
    if not isinstance(data, dict):
        raise APIError("Request body must be a JSON object", 400, "INVALID_JSON")
    return data


def load(schema, partial=False):
    """Validate the JSON body with a marshmallow schema."""
    return schema.load(json_body(), partial=partial)


def int_arg(name, default, minimum=None, maximum=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        raise APIError(f"Query parameter '{name}' must be an integer", 400, "INVALID_QUERY")
    if minimum is not None and value < minimum:
        raise APIError(f"Query parameter '{name}' must be >= {minimum}", 400, "INVALID_QUERY")
    if maximum is not None and value > maximum:
        raise APIError(f"Query parameter '{name}' must be <= {maximum}", 400, "INVALID_QUERY")
    return value


def float_arg(name, default, minimum=None, maximum=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        value = float(raw)
    except ValueError:
        raise APIError(f"Query parameter '{name}' must be a number", 400, "INVALID_QUERY")
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise APIError(f"Query parameter '{name}' must be between {minimum} and {maximum}",
                       400, "INVALID_QUERY")
    return value


def date_arg(name, default=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise APIError(f"Query parameter '{name}' must be a date (YYYY-MM-DD)", 400, "INVALID_QUERY")


def choice_arg(name, choices, default=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    if raw not in choices:
        raise APIError(f"Query parameter '{name}' must be one of: {', '.join(choices)}",
                       400, "INVALID_QUERY")
    return raw


def apply_sorting(stmt, model, allowed, default="-created_at"):
    """Apply ?sort=field or ?sort=-field (descending) restricted to an allow-list."""
    sort = request.args.get("sort", default)
    direction = desc if sort.startswith("-") else asc
    field = sort.lstrip("-")
    if field not in allowed:
        raise APIError(f"Cannot sort by '{field}'. Allowed: {', '.join(sorted(allowed))}",
                       400, "INVALID_QUERY")
    return stmt.order_by(direction(getattr(model, field)), model.id)


def paginate(stmt, schema):
    """Paginate a select statement and serialise with the given (many=True) schema."""
    page = int_arg("page", 1, minimum=1)
    per_page = int_arg("per_page", 20, minimum=1, maximum=current_app.config["MAX_PAGE_SIZE"])
    result = db.paginate(stmt, page=page, per_page=per_page, error_out=False)
    meta = {
        "page": result.page,
        "per_page": result.per_page,
        "total": result.total,
        "pages": result.pages,
        "has_next": result.has_next,
        "has_prev": result.has_prev,
    }
    return schema.dump(result.items), meta


def apply_updates(obj, data: dict):
    for key, value in data.items():
        setattr(obj, key, value)
    return obj


def pct(numerator, denominator, ndigits=2):
    if not denominator:
        return None
    return round(numerator * 100.0 / denominator, ndigits)
