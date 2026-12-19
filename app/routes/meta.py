from flask import Blueprint, current_app

from app.extensions import db, limiter
from app.utils.openapi import SWAGGER_HTML, build_spec
from app.utils.responses import success

bp = Blueprint("meta", __name__, url_prefix="/api")


@bp.get("/health")
@limiter.exempt
def health():
    """Health check (database connectivity and AI configuration)."""
    try:
        db.session.execute(db.text("SELECT 1"))
        database = "ok"
    except Exception:  # noqa: BLE001
        database = "unavailable"
    return success({"status": "ok" if database == "ok" else "degraded", "database": database,
                    "ai_configured": bool(current_app.config.get("GEMINI_API_KEY"))})


@bp.get("/openapi.json")
def openapi():
    """OpenAPI 3 specification."""
    return build_spec(current_app)


@bp.get("/docs")
def docs():
    """Swagger UI."""
    return SWAGGER_HTML, 200, {"Content-Type": "text/html; charset=utf-8"}
