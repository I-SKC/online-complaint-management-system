"""Registration, login and logout routes for users and administrators."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp

from models import user as user_model
from routes.decorators import current_user, safe_next_url

auth_bp = Blueprint("auth", __name__)
admin_auth_bp = Blueprint("admin_auth", __name__, url_prefix="/admin")

MOBILE_PATTERN = r"^[0-9]{10}$"
NAME_PATTERN = r"^[A-Za-z][A-Za-z .'-]*$"
PASSWORD_PATTERN = r"^(?=.*[A-Za-z])(?=.*\d).+$"
PASSWORD_HINT = "At least 8 characters, with at least one letter and one number."


class RegistrationForm(FlaskForm):
    full_name = StringField(
        "Full name",
        validators=[
            DataRequired("Please enter your full name."),
            Length(min=3, max=100, message="Full name must be between 3 and 100 characters."),
            Regexp(NAME_PATTERN, message="Use letters, spaces, dots, apostrophes or hyphens only."),
        ],
    )
    email = StringField(
        "Email address",
        validators=[
            DataRequired("Please enter your email address."),
            Length(max=150, message="Email address is too long."),
            Email("Enter a valid email address, for example name@example.com."),
        ],
    )
    mobile = StringField(
        "Mobile number",
        validators=[
            DataRequired("Please enter your mobile number."),
            Regexp(MOBILE_PATTERN, message="Enter a valid 10-digit mobile number (digits only)."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired("Please enter a password."),
            Length(min=8, max=64, message="Password must be between 8 and 64 characters."),
            Regexp(PASSWORD_PATTERN, message="Password must contain at least one letter and one number."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired("Please confirm your password."),
            EqualTo("password", message="Passwords do not match."),
        ],
    )
    submit = SubmitField("Create account")


class LoginForm(FlaskForm):
    email = StringField(
        "Email address",
        validators=[
            DataRequired("Please enter your email address."),
            Email("Enter a valid email address."),
        ],
    )
    password = PasswordField(
        "Password", validators=[DataRequired("Please enter your password.")]
    )
    submit = SubmitField("Login")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _start_session(user):
    """Store a clean session for the logged-in user (prevents session fixation)."""
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["full_name"] = user["full_name"]
    session["role"] = user["role"]


def _home_for(role):
    if role == "admin":
        return url_for("admin.dashboard")
    return url_for("user.dashboard")


# ---------------------------------------------------------------------------
# User registration / login / logout
# ---------------------------------------------------------------------------

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(_home_for(current_user()["role"]))

    form = RegistrationForm()
    if form.validate_on_submit():
        try:
            user_model.create_user(
                form.full_name.data,
                form.email.data,
                form.mobile.data,
                form.password.data,
                role="user",
            )
        except user_model.DuplicateEmailError:
            form.email.errors = list(form.email.errors) + [
                "An account with this email already exists. Please log in instead."
            ]
        else:
            flash("Registration successful. Please log in to continue.", "success")
            return redirect(url_for("auth.login"))

    return render_template("register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(_home_for(current_user()["role"]))

    form = LoginForm()
    next_url = safe_next_url(request.form.get("next") or request.args.get("next"))

    if form.validate_on_submit():
        user = user_model.get_user_by_email(form.email.data)
        if user is None or not user_model.verify_password(user, form.password.data):
            flash("Invalid email or password. Please try again.", "danger")
        elif user["role"] != "user":
            flash(
                "This login page is for users only. Administrators must use the Admin Login page.",
                "warning",
            )
            return redirect(url_for("admin_auth.admin_login"))
        else:
            _start_session(user)
            flash("Welcome back, %s." % user["full_name"], "success")
            return redirect(next_url or url_for("user.dashboard"))

    return render_template("login.html", form=form, next_url=next_url)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Admin login / logout (separate interface at /admin/login)
# ---------------------------------------------------------------------------

@admin_auth_bp.route("/login", methods=["GET", "POST"])
def admin_login():
    if current_user():
        if current_user()["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("user.dashboard"))

    form = LoginForm()
    next_url = safe_next_url(request.form.get("next") or request.args.get("next"))

    if form.validate_on_submit():
        user = user_model.get_user_by_email(form.email.data)
        if user is None or not user_model.verify_password(user, form.password.data):
            flash("Invalid email or password. Please try again.", "danger")
        elif user["role"] != "admin":
            flash(
                "This account is a normal user account. Please use the User Login page.",
                "warning",
            )
            return redirect(url_for("auth.login"))
        else:
            _start_session(user)
            flash("Welcome to the admin panel, %s." % user["full_name"], "success")
            return redirect(next_url or url_for("admin.dashboard"))

    return render_template("admin_login.html", form=form, next_url=next_url)


@admin_auth_bp.route("/logout", methods=["POST"])
def admin_logout():
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("admin_auth.admin_login"))
