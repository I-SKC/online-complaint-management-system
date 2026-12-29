"""Application configuration for OCMS.

All secrets and database credentials come from environment variables.
Local development values are read from the `.env` file (see `.env.example`).
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load .env from the project root, no matter where the app is started from.
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _as_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class Config:
    """Base configuration used by the Flask app and init_admin.py."""

    # --- Security -----------------------------------------------------------
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-insecure-secret-change-me")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Set SESSION_COOKIE_SECURE=1 when the app runs behind HTTPS.
    SESSION_COOKIE_SECURE = _as_bool(os.getenv("SESSION_COOKIE_SECURE"), False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)

    # --- Database (MySQL) ---------------------------------------------------
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "online_complaint_management")

    # --- Misc ---------------------------------------------------------------
    DEBUG = _as_bool(os.getenv("FLASK_DEBUG"), False)
    MAX_CONTENT_LENGTH = 1024 * 1024  # 1 MB request limit
    JSON_SORT_KEYS = False
