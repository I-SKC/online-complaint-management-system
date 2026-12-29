"""Category, complaint and history data access for OCMS.

Business rules live here so the routes stay thin:
  * unique reference numbers in the form OCMS-YYYY-XXXXXX
  * every change to a complaint is written to complaint_history
  * resolved_at is set when a complaint becomes Resolved (or Closed) and
    cleared again when it is reopened
"""
import secrets
from datetime import datetime

from models import db
from models.db import ConstraintError, transaction

STATUSES = ("Submitted", "Under Review", "In Progress", "Resolved", "Closed")
RESOLVED_STATUSES = ("Resolved", "Closed")
REFERENCE_PREFIX = "OCMS"
MAX_REFERENCE_ATTEMPTS = 25

STATUS_CLASSES = {
    "Submitted": "status-submitted",
    "Under Review": "status-under-review",
    "In Progress": "status-in-progress",
    "Resolved": "status-resolved",
    "Closed": "status-closed",
}


class CategoryExistsError(Exception):
    """Raised when a category name is already in use."""


class CategoryInUseError(Exception):
    """Raised when a category cannot be deleted because complaints use it."""


class ComplaintNotFoundError(Exception):
    """Raised when a complaint id does not exist."""


def status_class(status):
    """CSS class for a status badge."""
    return STATUS_CLASSES.get(status, "status-submitted")


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

def list_categories():
    """All categories with the number of complaints that use each one."""
    return db.query_all(
        "SELECT c.id, c.category_name, c.description, c.created_at, "
        "       (SELECT COUNT(*) FROM complaints cp WHERE cp.category_id = c.id) AS complaint_count "
        "FROM categories c ORDER BY c.id ASC"
    )


def get_category(category_id):
    return db.query_one(
        "SELECT id, category_name, description, created_at FROM categories WHERE id = %s",
        (category_id,),
    )


def category_in_use(category_id):
    """Return the number of complaints linked to a category."""
    row = db.query_one(
        "SELECT COUNT(*) AS total FROM complaints WHERE category_id = %s",
        (category_id,),
    )
    return int(row["total"]) if row else 0


def create_category(category_name, description=None):
    name = (category_name or "").strip()
    desc = (description or "").strip() or None
    try:
        return db.execute(
            "INSERT INTO categories (category_name, description) VALUES (%s, %s)",
            (name, desc),
        )
    except ConstraintError as exc:
        raise CategoryExistsError("A category named '%s' already exists." % name) from exc


def update_category(category_id, category_name, description=None):
    name = (category_name or "").strip()
    desc = (description or "").strip() or None
    try:
        db.execute(
            "UPDATE categories SET category_name = %s, description = %s WHERE id = %s",
            (name, desc, category_id),
        )
    except ConstraintError as exc:
        raise CategoryExistsError("A category named '%s' already exists." % name) from exc


def delete_category(category_id):
    """Delete a category only when no complaint uses it."""
    if category_in_use(category_id) > 0:
        raise CategoryInUseError(
            "This category is used by existing complaints, so it cannot be deleted. "
            "You can rename it or edit its description instead."
        )
    try:
        db.execute("DELETE FROM categories WHERE id = %s", (category_id,))
    except ConstraintError as exc:
        raise CategoryInUseError(
            "This category is used by existing complaints, so it cannot be deleted."
        ) from exc


# ---------------------------------------------------------------------------
# Complaint queries
# ---------------------------------------------------------------------------

_BASE_SELECT = (
    "SELECT c.id, c.reference_number, c.user_id, c.subject, c.category_id, "
    "       c.description, c.status, c.admin_remarks, c.resolution_details, "
    "       c.created_at, c.updated_at, c.resolved_at, "
    "       cat.category_name, u.full_name AS user_name, u.email AS user_email, "
    "       u.mobile AS user_mobile "
    "FROM complaints c "
    "JOIN categories cat ON cat.id = c.category_id "
    "JOIN users u ON u.id = c.user_id "
)


def get_complaint_by_id(complaint_id):
    return db.query_one(_BASE_SELECT + "WHERE c.id = %s", (complaint_id,))


def get_complaint_by_reference(reference_number):
    reference = (reference_number or "").strip().upper()
    return db.query_one(
        _BASE_SELECT + "WHERE c.reference_number = %s", (reference,)
    )


def reference_exists(reference_number):
    row = db.query_one(
        "SELECT id FROM complaints WHERE reference_number = %s",
        (reference_number,),
    )
    return row is not None


def list_complaints_by_user(user_id, limit=None):
    sql = (
        "SELECT c.id, c.reference_number, c.subject, c.category_id, c.status, "
        "       c.created_at, c.updated_at, c.resolved_at, cat.category_name "
        "FROM complaints c "
        "JOIN categories cat ON cat.id = c.category_id "
        "WHERE c.user_id = %s "
        "ORDER BY c.created_at DESC, c.id DESC"
    )
    params = [user_id]
    if limit is not None:
        sql += " LIMIT %s"
        params.append(int(limit))
    return db.query_all(sql, tuple(params))


def _like(term):
    """Build a safe LIKE pattern: %, _ and \\ in user input are treated literally."""
    escaped = (
        term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    return "%" + escaped + "%"


def list_all_complaints(search=None, category_id=None, status=None, limit=None):
    """Complaints for the admin, newest first, with optional filters."""
    sql = [
        "SELECT c.id, c.reference_number, c.subject, c.category_id, c.status, "
        "       c.created_at, c.updated_at, c.resolved_at, cat.category_name, "
        "       u.full_name AS user_name, u.email AS user_email "
        "FROM complaints c "
        "JOIN categories cat ON cat.id = c.category_id "
        "JOIN users u ON u.id = c.user_id"
    ]
    where = []
    params = []

    search = (search or "").strip()
    if search:
        pattern = _like(search)
        where.append(
            "(c.reference_number LIKE %s OR c.subject LIKE %s OR u.full_name LIKE %s OR u.email LIKE %s)"
        )
        params.extend([pattern, pattern, pattern, pattern])
    if category_id:
        where.append("c.category_id = %s")
        params.append(int(category_id))
    if status in STATUSES:
        where.append("c.status = %s")
        params.append(status)

    if where:
        sql.append("WHERE " + " AND ".join(where))
    sql.append("ORDER BY c.created_at DESC, c.id DESC")
    if limit is not None:
        sql.append("LIMIT %s")
        params.append(int(limit))

    return db.query_all(" ".join(sql), tuple(params))


# ---------------------------------------------------------------------------
# Creating complaints and reference numbers
# ---------------------------------------------------------------------------

def _random_suffix():
    """A random 6-digit suffix for a reference number, e.g. '042917'."""
    return "%06d" % secrets.randbelow(1000000)


def generate_reference_number():
    """Return a reference number that is not yet in the database."""
    year = datetime.now().year
    for _ in range(MAX_REFERENCE_ATTEMPTS):
        reference = "%s-%s-%s" % (REFERENCE_PREFIX, year, _random_suffix())
        if not reference_exists(reference):
            return reference
    raise RuntimeError("Could not generate a unique reference number. Please try again.")


def create_complaint(user_id, subject, category_id, description):
    """Create a complaint with a unique reference number and its first history row.

    Returns a dict with `id` and `reference_number`.
    """
    if get_category(category_id) is None:
        raise ValueError("Please select a valid category.")

    last_error = None
    for _ in range(MAX_REFERENCE_ATTEMPTS):
        reference = generate_reference_number()
        try:
            with transaction() as cur:
                cur.execute(
                    "INSERT INTO complaints "
                    "(reference_number, user_id, subject, category_id, description, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        reference,
                        user_id,
                        subject.strip(),
                        category_id,
                        description.strip(),
                        "Submitted",
                    ),
                )
                complaint_id = cur.lastrowid
                cur.execute(
                    "INSERT INTO complaint_history "
                    "(complaint_id, previous_status, new_status, remarks, updated_by) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (
                        complaint_id,
                        None,
                        "Submitted",
                        "Complaint submitted by the user.",
                        user_id,
                    ),
                )
            return {"id": complaint_id, "reference_number": reference}
        except ConstraintError as exc:
            # Another request may have taken the same reference number.
            last_error = exc
            if reference_exists(reference):
                continue
            raise
    raise RuntimeError(
        "Could not generate a unique reference number. Please try again."
    ) from last_error


# ---------------------------------------------------------------------------
# History and statistics
# ---------------------------------------------------------------------------

def get_history(complaint_id):
    """Full audit trail for one complaint, oldest first."""
    return db.query_all(
        "SELECT h.id, h.complaint_id, h.previous_status, h.new_status, h.remarks, "
        "       h.created_at, h.updated_by, u.full_name AS updated_by_name, "
        "       u.role AS updated_by_role "
        "FROM complaint_history h "
        "JOIN users u ON u.id = h.updated_by "
        "WHERE h.complaint_id = %s "
        "ORDER BY h.created_at ASC, h.id ASC",
        (complaint_id,),
    )


def _status_counts(rows):
    counts = {status: 0 for status in STATUSES}
    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] = int(row["total"])
    return counts


def get_user_stats(user_id):
    """Status counts for one user's complaints, plus `total`."""
    rows = db.query_all(
        "SELECT status, COUNT(*) AS total FROM complaints WHERE user_id = %s GROUP BY status",
        (user_id,),
    )
    counts = _status_counts(rows)
    counts["total"] = sum(counts[status] for status in STATUSES)
    return counts


def get_admin_stats():
    """Status counts for all complaints, plus user, category and open counts."""
    rows = db.query_all(
        "SELECT status, COUNT(*) AS total FROM complaints GROUP BY status"
    )
    counts = _status_counts(rows)
    counts["total"] = sum(counts[status] for status in STATUSES)
    counts["open"] = counts["total"] - counts["Resolved"] - counts["Closed"]
    users_row = db.query_one("SELECT COUNT(*) AS total FROM users WHERE role = 'user'")
    categories_row = db.query_one("SELECT COUNT(*) AS total FROM categories")
    counts["users"] = int(users_row["total"]) if users_row else 0
    counts["categories"] = int(categories_row["total"]) if categories_row else 0
    return counts


# ---------------------------------------------------------------------------
# Admin updates (status, category, remarks, resolution)
# ---------------------------------------------------------------------------

def update_complaint(
    complaint_id,
    category_id,
    status,
    admin_remarks,
    resolution_details,
    updated_by,
):
    """Update a complaint and log every change into complaint_history.

    Returns a dict: {"changed": bool, "history_written": bool,
    "changes": [text, ...], "complaint": <row after update>}.
    """
    if status not in STATUSES:
        raise ValueError("Invalid status: %r" % (status,))

    remarks_text = (admin_remarks or "").strip()
    resolution_text = (resolution_details or "").strip()

    with transaction() as cur:
        cur.execute(
            "SELECT c.id, c.status, c.category_id, c.admin_remarks, c.resolution_details, "
            "       c.resolved_at, cat.category_name "
            "FROM complaints c JOIN categories cat ON cat.id = c.category_id "
            "WHERE c.id = %s FOR UPDATE",
            (complaint_id,),
        )
        current = cur.fetchone()
        if current is None:
            raise ComplaintNotFoundError("Complaint not found.")

        cur.execute(
            "SELECT id, category_name FROM categories WHERE id = %s",
            (category_id,),
        )
        new_category = cur.fetchone()
        if new_category is None:
            raise ValueError("Please select a valid category.")
        category_id = int(new_category["id"])

        changes = []
        status_changed = status != current["status"]
        if status_changed:
            changes.append(
                "Status changed from '%s' to '%s'." % (current["status"], status)
            )
        if category_id != int(current["category_id"]):
            changes.append(
                "Category changed from '%s' to '%s'."
                % (current["category_name"], new_category["category_name"])
            )
        if remarks_text != (current["admin_remarks"] or "").strip():
            changes.append("Admin remarks updated.")
        if resolution_text != (current["resolution_details"] or "").strip():
            changes.append("Resolution details updated.")

        if not changes:
            return {
                "changed": False,
                "history_written": False,
                "changes": [],
                "complaint": get_complaint_by_id(complaint_id),
            }

        resolved_at = current["resolved_at"]
        if status_changed:
            if status in RESOLVED_STATUSES:
                if resolved_at is None:
                    resolved_at = datetime.now().replace(microsecond=0)
            else:
                # Reopened complaint: it is no longer resolved.
                resolved_at = None

        cur.execute(
            "UPDATE complaints SET category_id = %s, status = %s, admin_remarks = %s, "
            "       resolution_details = %s, resolved_at = %s, updated_at = NOW() "
            "WHERE id = %s",
            (
                category_id,
                status,
                remarks_text or None,
                resolution_text or None,
                resolved_at,
                complaint_id,
            ),
        )

        history_remarks = " ".join(changes)
        if status_changed and remarks_text:
            history_remarks += " Remarks: " + remarks_text
        history_remarks = history_remarks[:60000]

        cur.execute(
            "INSERT INTO complaint_history "
            "(complaint_id, previous_status, new_status, remarks, updated_by) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                complaint_id,
                current["status"],
                status,
                history_remarks,
                updated_by,
            ),
        )

    return {
        "changed": True,
        "history_written": True,
        "changes": changes,
        "complaint": get_complaint_by_id(complaint_id),
    }
