"""Admin routes: dashboard, complaint management and category management."""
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
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from models import complaint as complaint_model
from routes.decorators import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

STATUSES = complaint_model.STATUSES
RESOLVED_STATUSES = complaint_model.RESOLVED_STATUSES


class ComplaintUpdateForm(FlaskForm):
    status = SelectField(
        "Status",
        choices=[(status, status) for status in STATUSES],
        validators=[DataRequired("Please select a status.")],
    )
    category_id = SelectField(
        "Category", coerce=int, validators=[DataRequired("Please select a category.")]
    )
    # These two fields are optional: an empty value passes Length(max=...).
    # Do not add Optional() here, because it stops the custom validator below.
    admin_remarks = TextAreaField(
        "Admin remarks",
        validators=[
            Length(max=2000, message="Admin remarks must be 2000 characters or fewer."),
        ],
    )
    resolution_details = TextAreaField(
        "Resolution details",
        validators=[
            Length(max=3000, message="Resolution details must be 3000 characters or fewer."),
        ],
    )
    submit = SubmitField("Save changes")

    def validate_resolution_details(self, field):
        """Resolved and Closed complaints need resolution details."""
        if self.status.data in RESOLVED_STATUSES and not (field.data or "").strip():
            raise ValidationError(
                "Please add resolution details before marking the complaint as "
                "Resolved or Closed."
            )


class CategoryForm(FlaskForm):
    category_name = StringField(
        "Category name",
        validators=[
            DataRequired("Please enter a category name."),
            Length(min=2, max=80, message="Category name must be between 2 and 80 characters."),
        ],
    )
    description = TextAreaField(
        "Description",
        validators=[
            Optional(),
            Length(max=255, message="Description must be 255 characters or fewer."),
        ],
    )
    submit = SubmitField("Add category")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    stats = complaint_model.get_admin_stats()
    recent = complaint_model.list_all_complaints(limit=8)
    return render_template(
        "admin_dashboard.html",
        stats=stats,
        recent=recent,
        statuses=STATUSES,
        active="admin_dashboard",
    )


# ---------------------------------------------------------------------------
# Complaints
# ---------------------------------------------------------------------------

@admin_bp.route("/complaints")
@admin_required
def complaints():
    search = (request.args.get("q") or "").strip()[:100]
    category_id = request.args.get("category", type=int) or 0
    status = (request.args.get("status") or "").strip()
    if status not in STATUSES:
        status = ""

    categories = complaint_model.list_categories()
    valid_category_ids = [c["id"] for c in categories]
    if category_id not in valid_category_ids:
        category_id = 0

    results = complaint_model.list_all_complaints(
        search=search,
        category_id=category_id or None,
        status=status or None,
        limit=200,
    )

    return render_template(
        "manage_complaints.html",
        complaints=results,
        categories=categories,
        statuses=STATUSES,
        q=search,
        selected_category=category_id,
        selected_status=status,
        filters_active=bool(search or category_id or status),
        active="admin_complaints",
    )


@admin_bp.route("/complaints/<int:complaint_id>", methods=["GET", "POST"])
@admin_required
def complaint_details(complaint_id):
    complaint = complaint_model.get_complaint_by_id(complaint_id)
    if complaint is None:
        abort(404)

    form = ComplaintUpdateForm()
    form.category_id.choices = [
        (c["id"], c["category_name"]) for c in complaint_model.list_categories()
    ]

    if request.method == "GET":
        form.status.data = complaint["status"]
        form.category_id.data = complaint["category_id"]
        form.admin_remarks.data = complaint["admin_remarks"] or ""
        form.resolution_details.data = complaint["resolution_details"] or ""

    if form.validate_on_submit():
        result = complaint_model.update_complaint(
            complaint_id,
            category_id=form.category_id.data,
            status=form.status.data,
            admin_remarks=form.admin_remarks.data,
            resolution_details=form.resolution_details.data,
            updated_by=session["user_id"],
        )
        if result["changed"]:
            flash(
                "Complaint %s updated. Current status: %s."
                % (complaint["reference_number"], form.status.data),
                "success",
            )
        else:
            flash("No changes were made to this complaint.", "info")
        return redirect(url_for("admin.complaint_details", complaint_id=complaint_id))

    complaint = complaint_model.get_complaint_by_id(complaint_id)
    history = complaint_model.get_history(complaint_id)
    return render_template(
        "complaint_details.html",
        complaint=complaint,
        form=form,
        history=history,
        active="admin_complaints",
    )


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

@admin_bp.route("/categories", methods=["GET", "POST"])
@admin_required
def categories():
    form = CategoryForm()

    if form.validate_on_submit():
        try:
            complaint_model.create_category(form.category_name.data, form.description.data)
        except complaint_model.CategoryExistsError as exc:
            form.category_name.errors = list(form.category_name.errors) + [str(exc)]
        else:
            flash("Category added successfully.", "success")
            return redirect(url_for("admin.categories"))

    return render_template(
        "manage_categories.html",
        form=form,
        categories=complaint_model.list_categories(),
        active="admin_categories",
    )


@admin_bp.route("/categories/<int:category_id>/edit", methods=["POST"])
@admin_required
def edit_category(category_id):
    category = complaint_model.get_category(category_id)
    if category is None:
        abort(404)

    form = CategoryForm()
    if not form.validate_on_submit():
        for field_name, errors in form.errors.items():
            for error in errors:
                flash(error, "danger")
        return redirect(url_for("admin.categories"))

    try:
        complaint_model.update_category(
            category_id, form.category_name.data, form.description.data
        )
    except complaint_model.CategoryExistsError as exc:
        flash(str(exc), "danger")
    else:
        flash("Category updated successfully.", "success")
    return redirect(url_for("admin.categories"))


@admin_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@admin_required
def delete_category(category_id):
    category = complaint_model.get_category(category_id)
    if category is None:
        abort(404)

    try:
        complaint_model.delete_category(category_id)
    except complaint_model.CategoryInUseError as exc:
        flash(str(exc), "danger")
    else:
        flash("Category '%s' deleted successfully." % category["category_name"], "success")
    return redirect(url_for("admin.categories"))
