"""Student OS application factory."""
import logging
import os

from flask import Flask
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import config_by_name


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    """SQLite ignores ON DELETE CASCADE unless foreign keys are enabled per connection."""
    module = type(dbapi_connection).__module__
    if module.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_name=None):
    config_name = config_name or os.getenv("FLASK_ENV_CONFIG") or os.getenv("APP_ENV", "development")
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_by_name[config_name])
    app.json.sort_keys = False

    if not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("DATABASE_URL must be set in production")
    if config_name == "production" and (
            "change-me" in app.config["SECRET_KEY"] or "change-me" in app.config["JWT_SECRET_KEY"]):
        raise RuntimeError("SECRET_KEY and JWT_SECRET_KEY must be set in production")
    os.makedirs(app.instance_path, exist_ok=True)
    logging.basicConfig(level=logging.INFO if not app.debug else logging.DEBUG)

    from app.extensions import bcrypt, cors, db, jwt, limiter, migrate
    from app import models  # noqa: F401 - register models with SQLAlchemy metadata

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)  # batch mode = SQLite-safe ALTERs
    jwt.init_app(app)
    bcrypt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    app.config["RATELIMIT_DEFAULTS"] = app.config["RATELIMIT_DEFAULT"]
    limiter.init_app(app)

    from app.utils.errors import register_error_handlers
    from app.utils.jwt_handlers import register_jwt_handlers

    register_error_handlers(app)
    register_jwt_handlers(jwt)

    from app.routes import register_blueprints

    register_blueprints(app)
    _register_cli(app)
    return app


def _register_cli(app):
    @app.cli.command("generate-notifications")
    def generate_notifications():
        """Generate reminders for all users (run daily via cron / scheduler)."""
        from app.services.notification_service import generate_all

        print(f"Created {generate_all()} notifications")

    @app.cli.command("purge-tokens")
    def purge_tokens():
        """Delete expired entries from the token blocklist."""
        from app.services.auth_service import purge_expired_tokens

        purge_expired_tokens()
        print("Expired tokens purged")
