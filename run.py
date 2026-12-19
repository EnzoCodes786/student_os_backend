"""Entry point.

Development:  python run.py           (or: flask --app run.py run)
Production:   gunicorn "run:app" -w 4 -b 0.0.0.0:8000   (set APP_ENV=production)
"""
import os

from app import create_app

app = create_app(os.getenv("APP_ENV", "development"))

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")),
            debug=app.config.get("DEBUG", False))
