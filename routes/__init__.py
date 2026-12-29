"""Route blueprints for OCMS.

Registration happens in `register_blueprints(app)`, which is called by
`app.create_app()`.
"""
from routes.auth import admin_auth_bp, auth_bp
from routes.user import user_bp
from routes.complaints import complaints_bp
from routes.admin import admin_bp

ALL_BLUEPRINTS = (auth_bp, admin_auth_bp, user_bp, complaints_bp, admin_bp)


def register_blueprints(app):
    """Attach every blueprint to the Flask app."""
    for blueprint in ALL_BLUEPRINTS:
        app.register_blueprint(blueprint)
