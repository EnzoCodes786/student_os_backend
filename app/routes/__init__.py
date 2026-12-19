import importlib

BLUEPRINT_MODULES = (
    "meta", "auth", "academics", "attendance", "dsa", "internships", "projects", "skills",
    "interviews", "goals", "productivity", "notifications", "dashboard", "ai",
)


def register_blueprints(app):
    for name in BLUEPRINT_MODULES:
        try:
            module = importlib.import_module(f"app.routes.{name}")
        except ModuleNotFoundError as exc:
            if exc.name == f"app.routes.{name}":  # module not built yet
                continue
            raise
        app.register_blueprint(module.bp)
