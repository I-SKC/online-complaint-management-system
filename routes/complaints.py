"""User complaint routes: submit, track and view own complaints."""
from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length

from models import complaint as complaint_model
from routes.decorators import user_required

complaints_bp = Blueprint("complaints", __name__)


class ComplaintForm(FlaskForm):
    subject = StringField(
        "Subject",
        validators=[
            DataRequired("Please enter a short subject."),
            Length(min=5, max=150, message="Subject must be between 5 and 150 characters."),
        ],
    )
    category_id = SelectField(
        "Category",
        coerce=int,
        validators=[DataRequired("Please select a category.")],
    )
    description = TextAreaField(
        "Description",
        validators=[
            DataRequired("Please describe your complaint."),
            Length(
                min=20,
                max=3000,
                message="Description must be between 20 and 3000 characters.",
            ),
        ],
    )
    submit = SubmitField("Submit complaint")


@complaints_bp.route("/complaints/new", methods=["GET", "POST"])
@user_required
def submit():
    form = ComplaintForm()
    categories = complaint_model.list_categories()
    form.category_id.choices = [(0, "-- Select a category --")] + [
        (c["id"], c["category_name"]) for c in categories
    ]

    if form.validate_on_submit():
        result = complaint_model.create_complaint(
            session["user_id"],
            form.subject.data,
            form.category_id.data,
            form.description.data,
        )
        flash(
            "Complaint submitted successfully. Your reference number is %s."
            % result["reference_number"],
            "success",
        )
        return redirect(
            url_for("complaints.track", reference=result["reference_number"])
        )

    return render_template(
        "submit_complaint.html",
        form=form,
        categories=categories,
        active="submit",
    )


@complaints_bp.route("/track")
@user_required
def track():
    """Track one complaint by reference number, or list the user's complaints."""
    user_id = session["user_id"]
    reference = (request.args.get("reference") or "").strip().upper()[:30]
    complaints = complaint_model.list_complaints_by_user(user_id)

    complaint = None
    history = []
    if reference:
        found = complaint_model.get_complaint_by_reference(reference)
        # Users must only see their own complaints.
        if found is not None and found["user_id"] == user_id:
            complaint = found
            history = complaint_model.get_history(found["id"])
        else:
            flash(
                "No complaint found with reference number %s in your account. "
                "Check the reference number and try again." % reference,
                "warning",
            )

    return render_template(
        "track_complaint.html",
        complaints=complaints,
        complaint=complaint,
        history=history,
        reference=reference,
        active="track",
    )


@complaints_bp.route("/complaints/<int:complaint_id>")
@user_required
def detail(complaint_id):
    """Open one of the user's own complaints. Other users' complaints give 404."""
    complaint = complaint_model.get_complaint_by_id(complaint_id)
    if complaint is None or complaint["user_id"] != session["user_id"]:
        abort(404)
    return redirect(
        url_for("complaints.track", reference=complaint["reference_number"])
    )
