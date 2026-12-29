"""Create the first administrator account for OCMS.

Run from the project folder with the virtual environment active:

    python init_admin.py

The script reads these optional environment variables (from .env or the shell):
    ADMIN_FULL_NAME, ADMIN_EMAIL, ADMIN_MOBILE, ADMIN_PASSWORD

When a value is missing, the script asks for it in the terminal. The password
is typed without echo. Plaintext passwords are never stored: only the Werkzeug
hash is written to the `users` table.
"""
import getpass
import os
import re
import sys

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Make sure imports work when the script is started from another folder.
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app  # noqa: E402
from models import user as user_model  # noqa: E402
from models.db import DatabaseError  # noqa: E402

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_RE = re.compile(r"^[0-9]{10}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")
PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).+$")


def _env(name):
    value = os.getenv(name)
    return value if value not in (None, "") else None


def _ask(label, env_name, default=None, secret=False):
    """Return the env value, or ask the user when running interactively."""
    value = _env(env_name)
    if value is not None:
        return value.strip() if not secret else value

    if not sys.stdin.isatty():
        return default

    suffix = " [%s]" % default if default and not secret else ""
    prompt = "%s%s: " % (label, suffix)
    if secret:
        answer = getpass.getpass(prompt)
    else:
        answer = input(prompt).strip()
    return answer or (default if not secret else answer)


def _validate(full_name, email, mobile, password):
    errors = []
    if not full_name or not (3 <= len(full_name) <= 100) or not NAME_RE.match(full_name):
        errors.append("Full name must be 3-100 characters: letters, spaces, dots, apostrophes or hyphens.")
    if not email or len(email) > 150 or not EMAIL_RE.match(email):
        errors.append("Enter a valid email address.")
    if not mobile or not MOBILE_RE.match(mobile):
        errors.append("Mobile number must be exactly 10 digits.")
    if not password or not (8 <= len(password) <= 64) or not PASSWORD_RE.match(password):
        errors.append("Password must be 8-64 characters and contain at least one letter and one number.")
    return errors


def _interactive_details():
    print("Create the initial OCMS administrator account.")
    print("Press Ctrl+C to cancel.\n")
    full_name = _ask("Admin full name", "ADMIN_FULL_NAME", default="OCMS Administrator")
    email = _ask("Admin email", "ADMIN_EMAIL")
    mobile = _ask("Admin mobile (10 digits)", "ADMIN_MOBILE")

    # Passwords from the environment are used as-is (never stripped).
    password = _env("ADMIN_PASSWORD")
    if password is None:
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Error: the passwords do not match. Nothing was created.", file=sys.stderr)
            return None
    return full_name, email, mobile, password


def main():
    details = _interactive_details()
    if details is None:
        return 1

    full_name, email, mobile, password = details
    full_name = (full_name or "").strip()
    email = user_model.normalize_email(email or "")
    mobile = (mobile or "").strip()

    errors = _validate(full_name, email, mobile, password)
    if errors:
        for error in errors:
            print("Error: %s" % error, file=sys.stderr)
        return 1

    app = create_app()
    with app.app_context():
        existing = user_model.get_user_by_email(email)
        if existing is not None:
            if existing["role"] == "admin":
                print("An admin account with email %s already exists. Nothing to do." % email)
                return 0
            print(
                "The email %s already belongs to a normal user account. "
                "Use a different email for the administrator." % email,
                file=sys.stderr,
            )
            return 1

        # create_user() hashes the password with Werkzeug before the INSERT.
        user_model.create_user(full_name, email, mobile, password, role="admin")
        print("Admin account created successfully.")
        print("  Email: %s" % email)
        print("  Password: stored as a Werkzeug password hash (plain text is not saved)")
        print("\nLog in at: http://127.0.0.1:5000/admin/login")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DatabaseError as exc:
        print("Database error: %s" % exc, file=sys.stderr)
        print("Run database.sql in DBeaver or MySQL first, and check the DB_* values in .env.", file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was created.")
        sys.exit(130)
