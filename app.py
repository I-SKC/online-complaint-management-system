"""OCMS - Online Complaint Management System.

Application factory and shared error handling.

Run locally:
    source .venv/bin/activate
    python app.py
"""
import logging
from datetime import datetime

from flask import Flask, render_template, request, session, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect

from config import Config
from models import db as db_module
from models.complaint import STATUSES, status_class
from models.db import DatabaseError
from routes import register_blueprints
from routes.decorators import current_user

csrf = CSRFProtect()


def create_app(config_class=Config, config_overrides=None):
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)
    if config_overrides:
        app.config.update(config_overrides)

    if app.config["SECRET_KEY"] in ("", "dev-only-insecure-secret-change-me"):
        app.logger.warning(
            "SECRET_KEY is not set in .env. Set a strong random value before "
            "using the app outside local development."
        )

    csrf.init_app(app)
    db_module.init_app(app)
    register_blueprints(app)
    register_context(app)
    register_error_handlers(app)
    register_main_routes(app)
    return app


def register_main_routes(app):
    @app.route("/")
    def index():
        return render_template(
            "index.html",
            statuses=STATUSES,
            active="home",
        )


def register_context(app):
    @app.context_processor
    def inject_globals():
        role = session.get("role") if session.get("user_id") else None
        if role == "admin":
            logout_url = url_for("admin_auth.admin_logout")
        else:
            logout_url = url_for("auth.logout")
        return {
            "current_user": current_user(),
            "STATUSES": STATUSES,
            "status_class": status_class,
            "current_year": datetime.now().year,
            "logout_url": logout_url,
        }


def register_error_handlers(app):
    def render_error(code, title, message):
        return (
            render_template(
                "error.html", code=code, title=title, message=message
            ),
            code,
        )

    @app.errorhandler(400)
    def bad_request(error):
        return render_error(
            400,
            "Bad request",
            "The request could not be understood. Please go back and try again.",
        )

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        app.logger.warning("CSRF check failed for %s %s", request.method, request.path)
        return render_error(
            400,
            "Form expired or invalid",
            "The security token for this form is missing or has expired. "
            "Go back, reload the page and submit the form again.",
        )

    @app.errorhandler(403)
    def forbidden(error):
        return render_error(
            403,
            "Access denied",
            "You do not have permission to open this page with your current account.",
        )

    @app.errorhandler(404)
    def not_found(error):
        return render_error(
            404,
            "Page not found",
            "The page or record you requested does not exist, or it does not belong to your account.",
        )

    @app.errorhandler(405)
    def method_not_allowed(error):
        return render_error(
            405,
            "Action not allowed",
            "This action is not allowed on this page. Please use the buttons in the app.",
        )

    @app.errorhandler(DatabaseError)
    def database_error(error):
        app.logger.error("Database error on %s %s: %s", request.method, request.path, error)
        return render_error(
            503,
            "Database unavailable",
            "%s If the problem continues, check your MySQL server and the DB_* "
            "settings in the .env file." % str(error),
        )

    @app.errorhandler(500)
    def server_error(error):
        app.logger.exception("Unexpected server error on %s %s", request.method, request.path)
        return render_error(
            500,
            "Something went wrong",
            "An unexpected error occurred on the server. Please try again.",
        )


app = create_app()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    # Use 127.0.0.1 for local development. Change host only for a real deployment.
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=bool(app.config.get("DEBUG")),
    )
