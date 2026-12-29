"""User data access and password helpers for OCMS."""
from werkzeug.security import check_password_hash, generate_password_hash

from models import db
from models.db import ConstraintError

# PBKDF2-SHA256 works on every Python 3 build (some macOS Python builds ship
# without hashlib.scrypt, which is Werkzeug's default).
PASSWORD_HASH_METHOD = "pbkdf2:sha256"

ROLES = ("user", "admin")


class DuplicateEmailError(Exception):
    """Raised when a user tries to register with an email that already exists."""


def normalize_email(email):
    """Emails are stored and compared in lower case without extra spaces."""
    return (email or "").strip().lower()


def get_user_by_email(email):
    return db.query_one(
        "SELECT id, full_name, email, mobile, password_hash, role, created_at "
        "FROM users WHERE email = %s",
        (normalize_email(email),),
    )


def get_user_by_id(user_id):
    return db.query_one(
        "SELECT id, full_name, email, mobile, password_hash, role, created_at "
        "FROM users WHERE id = %s",
        (user_id,),
    )


def email_exists(email):
    return get_user_by_email(email) is not None


def verify_password(user, password):
    """Check a plain password against the stored Werkzeug hash."""
    if not user or not user.get("password_hash"):
        return False
    return check_password_hash(user["password_hash"], password or "")


def create_user(full_name, email, mobile, password, role="user"):
    """Create a user with a hashed password. Returns the new user id."""
    if role not in ROLES:
        raise ValueError("Invalid role: %r" % (role,))
    password_hash = generate_password_hash(password, method=PASSWORD_HASH_METHOD)
    try:
        return db.execute(
            "INSERT INTO users (full_name, email, mobile, password_hash, role) "
            "VALUES (%s, %s, %s, %s, %s)",
            (full_name.strip(), normalize_email(email), mobile.strip(), password_hash, role),
        )
    except ConstraintError as exc:
        raise DuplicateEmailError("An account with this email already exists.") from exc


def update_profile(user_id, full_name, mobile):
    """Update the editable profile fields of a user."""
    db.execute(
        "UPDATE users SET full_name = %s, mobile = %s WHERE id = %s",
        (full_name.strip(), mobile.strip(), user_id),
    )


def update_password(user_id, new_password):
    """Store a new Werkzeug password hash for the user."""
    db.execute(
        "UPDATE users SET password_hash = %s WHERE id = %s",
        (generate_password_hash(new_password, method=PASSWORD_HASH_METHOD), user_id),
    )
