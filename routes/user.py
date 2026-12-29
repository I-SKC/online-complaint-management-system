"""User dashboard and profile routes."""
from flask import Blueprint, flash, redirect, render_template, session, url_for
from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp

from models import user as user_model
from models import complaint as complaint_model
from routes.auth import MOBILE_PATTERN, NAME_PATTERN, PASSWORD_HINT, PASSWORD_PATTERN
from routes.decorators import user_required

user_bp = Blueprint("user", __name__)


class ProfileForm(FlaskForm):
    full_name = StringField(
        "Full name",
        validators=[
            DataRequired("Please enter your full name."),
            Length(min=3, max=100, message="Full name must be between 3 and 100 characters."),
            Regexp(NAME_PATTERN, message="Use letters, spaces, dots, apostrophes or hyphens only."),
        ],
    )
    mobile = StringField(
        "Mobile number",
        validators=[
            DataRequired("Please enter your mobile number."),
            Regexp(MOBILE_PATTERN, message="Enter a valid 10-digit mobile number (digits only)."),
        ],
    )
    submit = SubmitField("Save profile")


class PasswordForm(FlaskForm):
    current_password = PasswordField(
        "Current password", validators=[DataRequired("Please enter your current password.")]
    )
    new_password = PasswordField(
        "New password",
        validators=[
            DataRequired("Please enter a new password."),
            Length(min=8, max=64, message="Password must be between 8 and 64 characters."),
            Regexp(PASSWORD_PATTERN, message="Password must contain at least one letter and one number."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[
            DataRequired("Please confirm your new password."),
            EqualTo("new_password", message="New passwords do not match."),
        ],
    )
    submit = SubmitField("Change password")


@user_bp.route("/dashboard")
@user_required
def dashboard():
    user_id = session["user_id"]
    stats = complaint_model.get_user_stats(user_id)
    recent = complaint_model.list_complaints_by_user(user_id, limit=5)
    return render_template(
        "user_dashboard.html", stats=stats, recent=recent, active="dashboard"
    )


@user_bp.route("/profile", methods=["GET", "POST"])
@user_required
def profile():
    user = user_model.get_user_by_id(session["user_id"])
    if user is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "warning")
        return redirect(url_for("auth.login"))

    form = ProfileForm(obj=user)
    password_form = PasswordForm()

    if form.submit.data and form.validate_on_submit():
        user_model.update_profile(user["id"], form.full_name.data, form.mobile.data)
        session["full_name"] = form.full_name.data.strip()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("user.profile"))

    user = user_model.get_user_by_id(session["user_id"])
    stats = complaint_model.get_user_stats(user["id"])
    return render_template(
        "profile.html",
        form=form,
        password_form=password_form,
        user=user,
        stats=stats,
        password_hint=PASSWORD_HINT,
        active="profile",
    )


@user_bp.route("/profile/password", methods=["POST"])
@user_required
def change_password():
    user = user_model.get_user_by_id(session["user_id"])
    if user is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "warning")
        return redirect(url_for("auth.login"))

    form = ProfileForm(obj=user)
    password_form = PasswordForm()

    if password_form.validate_on_submit():
        if not user_model.verify_password(user, password_form.current_password.data):
            password_form.current_password.errors = list(
                password_form.current_password.errors
            ) + ["Your current password is incorrect."]
        elif password_form.current_password.data == password_form.new_password.data:
            password_form.new_password.errors = list(
                password_form.new_password.errors
            ) + ["The new password must be different from the current password."]
        else:
            user_model.update_password(user["id"], password_form.new_password.data)
            flash("Password changed successfully.", "success")
            return redirect(url_for("user.profile"))

    stats = complaint_model.get_user_stats(user["id"])
    return render_template(
        "profile.html",
        form=form,
        password_form=password_form,
        user=user,
        stats=stats,
        password_hint=PASSWORD_HINT,
        active="profile",
    )
