"""Tests for complaints, tracking, admin updates, history logging, categories and RBAC."""
import datetime
import re

from models import complaint as complaint_model

REFERENCE_RE = re.compile(r"^OCMS-\d{4}-\d{6}$")
DEFAULT_DESCRIPTION = (
    "I cannot reset my password since yesterday morning. Please help me with this issue."
)
DEFAULT_SUBJECT = "Cannot reset my password"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def submit_complaint_via_form(
    client, category_id, subject=DEFAULT_SUBJECT, category="Technical Support",
    description=DEFAULT_DESCRIPTION
):
    """Submit the complaint form. Returns (reference_number, response)."""
    resp = client.post(
        "/complaints/new",
        data={
            "subject": subject,
            "category_id": str(category_id),
            "description": description,
            "submit": "Submit complaint",
        },
        follow_redirects=True,
    )
    text = resp.get_data(as_text=True)
    match = re.search(r"reference number is (OCMS-\d{4}-\d{6})", text)
    assert resp.status_code == 200
    assert match, "No reference number was shown after submitting the complaint"
    return match.group(1), resp


def complaint_id_of(query, reference):
    rows = query("SELECT id FROM complaints WHERE reference_number = %s", (reference,))
    assert len(rows) == 1
    return rows[0]["id"]


def admin_update(client, complaint_pk, status, category_pk, remarks="", resolution=""):
    """Post the admin update form and return the response (no redirect follow)."""
    return client.post(
        "/admin/complaints/%d" % complaint_pk,
        data={
            "status": status,
            "category_id": str(category_pk),
            "admin_remarks": remarks,
            "resolution_details": resolution,
            "submit": "Save changes",
        },
        follow_redirects=True,
    )


def history_of(query, complaint_pk):
    return query(
        "SELECT * FROM complaint_history WHERE complaint_id = %s ORDER BY id ASC",
        (complaint_pk,),
    )


# ---------------------------------------------------------------------------
# Submit complaint
# ---------------------------------------------------------------------------

def test_submit_complaint_creates_reference_and_history(
    client, register_user, login_user, category_id, query
):
    register_user()
    login_user()

    ref, resp = submit_complaint_via_form(client, category_id("Technical Support"))
    text = resp.get_data(as_text=True)

    assert REFERENCE_RE.match(ref), ref
    assert ref.split("-")[1] == str(datetime.date.today().year)
    assert "%-06d" % int(ref.split("-")[2]) == ref.split("-")[2] or len(ref.split("-")[2]) == 6
    assert "Complaint submitted successfully" in text
    assert 'data-complaint="%s"' % ref in text
    assert DEFAULT_SUBJECT in text
    assert "Complaint History" in text

    rows = query("SELECT * FROM complaints WHERE reference_number = %s", (ref,))
    assert len(rows) == 1
    complaint = rows[0]
    assert complaint["status"] == "Submitted"
    assert complaint["subject"] == DEFAULT_SUBJECT
    assert complaint["category_id"] == category_id("Technical Support")
    assert complaint["resolved_at"] is None
    assert complaint["admin_remarks"] is None

    history = history_of(query, complaint["id"])
    assert len(history) == 1
    assert history[0]["previous_status"] is None
    assert history[0]["new_status"] == "Submitted"
    assert history[0]["remarks"] == "Complaint submitted by the user."


def test_each_complaint_gets_a_unique_reference(
    client, register_user, login_user, category_id, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")

    references = set()
    for number in range(5):
        ref, _ = submit_complaint_via_form(
            client,
            cat,
            subject="Printer issue number %d" % number,
        )
        assert REFERENCE_RE.match(ref)
        references.add(ref)

    assert len(references) == 5
    rows = query("SELECT COUNT(*) AS total FROM complaints")
    assert rows[0]["total"] == 5


def test_reference_generation_retries_on_collision(app, monkeypatch, query, category_id):
    with app.app_context():
        from models import user as user_model

        user_pk = user_model.create_user(
            "Test User", "test@example.com", "9876543210", "Password1"
        )
        cat = category_id("Technical Support")

        # First suffix is used, second call collides, third call gives a new suffix.
        suffixes = iter(["111111", "111111", "222222"])
        monkeypatch.setattr(complaint_model, "_random_suffix", lambda: next(suffixes))

        first = complaint_model.create_complaint(
            user_pk, "First complaint subject", cat, "Description long enough for the first complaint."
        )
        second = complaint_model.create_complaint(
            user_pk, "Second complaint subject", cat, "Description long enough for the second complaint."
        )

        assert first["reference_number"].endswith("-111111")
        assert second["reference_number"].endswith("-222222")
        assert first["reference_number"] != second["reference_number"]

    rows = query("SELECT reference_number FROM complaints ORDER BY id ASC")
    assert [r["reference_number"] for r in rows] == [
        first["reference_number"],
        second["reference_number"],
    ]


def test_submit_complaint_validation_errors(
    client, register_user, login_user, query
):
    register_user()
    login_user()
    resp = client.post(
        "/complaints/new",
        data={"subject": "abc", "category_id": "0", "description": "too short", "submit": "Submit complaint"},
    )
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Subject must be between 5 and 150 characters" in text
    assert "Please select a category" in text
    assert "Description must be between 20 and 3000 characters" in text
    assert query("SELECT id FROM complaints") == []


def test_submit_complaint_rejects_unknown_category(
    client, register_user, login_user, query
):
    register_user()
    login_user()
    resp = client.post(
        "/complaints/new",
        data={
            "subject": "Valid subject here",
            "category_id": "99999",
            "description": DEFAULT_DESCRIPTION,
            "submit": "Submit complaint",
        },
    )
    assert resp.status_code == 200
    assert "Not a valid choice" in resp.get_data(as_text=True)
    assert query("SELECT id FROM complaints") == []


# ---------------------------------------------------------------------------
# Dashboard and tracking
# ---------------------------------------------------------------------------

def test_dashboard_shows_stat_counts(
    client, register_user, login_user, category_id, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    submit_complaint_via_form(client, cat, subject="First complaint subject")
    submit_complaint_via_form(client, cat, subject="Second complaint subject")

    resp = client.get("/dashboard")
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-stat="total">2<' in text
    assert 'data-stat="Submitted">2<' in text
    assert 'data-stat="Under Review">0<' in text
    assert 'data-stat="Resolved">0<' in text


def test_dashboard_empty_state(client, register_user, login_user):
    register_user()
    login_user()
    resp = client.get("/dashboard")
    text = resp.get_data(as_text=True)
    assert 'data-stat="total">0<' in text
    assert "You have not submitted any complaints yet" in text


def test_track_complaint_by_reference_and_list(
    client, register_user, login_user, category_id
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref_one, _ = submit_complaint_via_form(client, cat, subject="First complaint subject")
    ref_two, _ = submit_complaint_via_form(client, cat, subject="Second complaint subject")

    # List view
    resp = client.get("/track")
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert ref_one in text and ref_two in text
    assert "My Complaints (2)" in text

    # Detail view, lower-case reference must also work
    resp = client.get("/track?reference=" + ref_one.lower())
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-complaint="%s"' % ref_one in text
    assert "First complaint subject" in text
    assert "Second complaint subject" not in text
    assert "Complaint History" in text
    assert "No admin remarks yet." in text
    assert "No resolution details yet." in text
    # All five lifecycle stages are shown
    for status in ("Submitted", "Under Review", "In Progress", "Resolved", "Closed"):
        assert status in text


def test_track_complaint_unknown_reference(client, register_user, login_user):
    register_user()
    login_user()
    resp = client.get("/track?reference=OCMS-2026-000000")
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "No complaint found" in text
    assert "OCMS-2026-000000" in text


def test_user_cannot_access_another_users_complaint(
    client, register_user, login_user, category_id, query
):
    register_user()
    login_user()
    ref, _ = submit_complaint_via_form(client, category_id("Technical Support"))
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_user(full_name="Other Person", email="other@example.com", mobile="9111111111")
    login_user(email="other@example.com")

    # Tracking by reference number does not reveal the complaint
    resp = client.get("/track?reference=" + ref)
    text = resp.get_data(as_text=True)
    assert "No complaint found" in text
    assert DEFAULT_SUBJECT not in text

    # Opening the complaint id directly gives 404
    resp = client.get("/complaints/%d" % complaint_pk)
    assert resp.status_code == 404

    # The other user's dashboard does not count it
    resp = client.get("/dashboard")
    assert 'data-stat="total">0<' in resp.get_data(as_text=True)

    # The owner can still open it
    client.post("/logout")
    login_user()
    resp = client.get("/complaints/%d" % complaint_pk)
    assert resp.status_code == 302
    assert ref in resp.headers["Location"]


# ---------------------------------------------------------------------------
# Admin: update complaint, history and resolved_at
# ---------------------------------------------------------------------------

def test_admin_update_status_logs_history_and_sets_resolved_at(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()

    # Submitted -> Under Review
    resp = admin_update(
        client, complaint_pk, "Under Review", cat, remarks="We are checking this issue."
    )
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "updated. Current status: Under Review" in text

    row = query("SELECT * FROM complaints WHERE id = %s", (complaint_pk,))[0]
    assert row["status"] == "Under Review"
    assert row["admin_remarks"] == "We are checking this issue."
    assert row["resolved_at"] is None

    history = history_of(query, complaint_pk)
    assert len(history) == 2
    entry = history[-1]
    assert entry["previous_status"] == "Submitted"
    assert entry["new_status"] == "Under Review"
    assert "Status changed from 'Submitted' to 'Under Review'." in entry["remarks"]
    assert "We are checking this issue." in entry["remarks"]
    admin_row = query("SELECT id FROM users WHERE email = %s", ("admin@example.com",))[0]
    assert entry["updated_by"] == admin_row["id"]

    # Under Review -> Resolved, with resolution details
    resp = admin_update(
        client,
        complaint_pk,
        "Resolved",
        cat,
        remarks="Password reset link sent again.",
        resolution="The reset link had expired. A new link was sent and the user logged in.",
    )
    text = resp.get_data(as_text=True)
    assert "updated. Current status: Resolved" in text
    assert "History (3)" in text

    row = query("SELECT * FROM complaints WHERE id = %s", (complaint_pk,))[0]
    assert row["status"] == "Resolved"
    assert row["resolved_at"] is not None
    assert row["resolution_details"].startswith("The reset link had expired.")
    assert row["admin_remarks"] == "Password reset link sent again."

    history = history_of(query, complaint_pk)
    assert len(history) == 3
    assert history[-1]["previous_status"] == "Under Review"
    assert history[-1]["new_status"] == "Resolved"


def test_reopening_a_resolved_complaint_clears_resolved_at(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()
    admin_update(client, complaint_pk, "Resolved", cat, remarks="Done", resolution="Fixed the issue.")
    assert query("SELECT resolved_at FROM complaints WHERE id = %s", (complaint_pk,))[0]["resolved_at"] is not None

    admin_update(client, complaint_pk, "In Progress", cat, remarks="The problem came back.", resolution="Fixed the issue.")
    row = query("SELECT status, resolved_at FROM complaints WHERE id = %s", (complaint_pk,))[0]
    assert row["status"] == "In Progress"
    assert row["resolved_at"] is None

    history = history_of(query, complaint_pk)
    assert len(history) == 3
    assert history[-1]["previous_status"] == "Resolved"
    assert history[-1]["new_status"] == "In Progress"


def test_resolved_status_requires_resolution_details(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()

    for status in ("Resolved", "Closed"):
        resp = admin_update(client, complaint_pk, status, cat, remarks="", resolution="   ")
        assert resp.status_code == 200
        assert "Please add resolution details" in resp.get_data(as_text=True)

    row = query("SELECT status FROM complaints WHERE id = %s", (complaint_pk,))[0]
    assert row["status"] == "Submitted"
    assert len(history_of(query, complaint_pk)) == 1


def test_admin_update_rejects_invalid_status(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()
    resp = admin_update(client, complaint_pk, "Deleted", cat, remarks="x", resolution="")
    assert resp.status_code == 200
    assert "Not a valid choice" in resp.get_data(as_text=True)
    assert query("SELECT status FROM complaints WHERE id = %s", (complaint_pk,))[0]["status"] == "Submitted"


def test_admin_update_without_changes_does_not_add_history(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()
    resp = admin_update(client, complaint_pk, "Submitted", cat, remarks="", resolution="")
    assert "No changes were made to this complaint" in resp.get_data(as_text=True)
    assert len(history_of(query, complaint_pk)) == 1


def test_admin_category_and_remarks_changes_are_logged(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    tech = category_id("Technical Support")
    billing = category_id("Billing")
    ref, _ = submit_complaint_via_form(client, tech)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()
    resp = admin_update(
        client, complaint_pk, "Submitted", billing, remarks="This is a billing issue.", resolution=""
    )
    assert resp.status_code == 200

    row = query("SELECT category_id, admin_remarks, status FROM complaints WHERE id = %s", (complaint_pk,))[0]
    assert row["category_id"] == billing
    assert row["admin_remarks"] == "This is a billing issue."
    assert row["status"] == "Submitted"

    history = history_of(query, complaint_pk)
    assert len(history) == 2
    remarks = history[-1]["remarks"]
    assert "Category changed from 'Technical Support' to 'Billing'." in remarks
    assert "Admin remarks updated." in remarks
    assert history[-1]["previous_status"] == "Submitted"
    assert history[-1]["new_status"] == "Submitted"


def test_user_sees_status_remarks_resolution_and_history(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)
    client.post("/logout")

    register_admin()
    login_admin()
    admin_update(client, complaint_pk, "Under Review", cat, remarks="Checking with the team.")
    admin_update(
        client, complaint_pk, "Resolved", cat,
        remarks="Reset link sent again.",
        resolution="The old reset link had expired. A new link was sent.",
    )
    client.post("/admin/logout")

    login_user()
    resp = client.get("/track?reference=" + ref)
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert re.search(r"data-status>\s*Resolved\s*<", text)
    assert "Reset link sent again." in text
    assert "The old reset link had expired. A new link was sent." in text
    assert "Resolved on" in text
    assert "Not resolved yet" not in text
    assert "Checking with the team." in text
    assert "Complaint submitted by the user." in text
    assert "Status changed from &#39;Under Review&#39; to &#39;Resolved&#39;." in text


# ---------------------------------------------------------------------------
# Admin: dashboard, search and filters
# ---------------------------------------------------------------------------

def test_admin_dashboard_statistics(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref_one, _ = submit_complaint_via_form(client, cat, subject="First complaint subject")
    ref_two, _ = submit_complaint_via_form(client, cat, subject="Second complaint subject")
    client.post("/logout")

    other_pk = complaint_id_of(query, ref_two)
    register_user(full_name="Other Person", email="other@example.com", mobile="9111111111")
    login_user(email="other@example.com")
    submit_complaint_via_form(client, category_id("Billing"), subject="Wrong amount on my bill")
    client.post("/logout")

    register_admin()
    login_admin()
    admin_update(client, other_pk, "Under Review", cat, remarks="Looking into it.")

    resp = client.get("/admin/dashboard")
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-stat="total">3<' in text
    assert 'data-stat="Submitted">2<' in text
    assert 'data-stat="Under Review">1<' in text
    assert 'data-stat="open">3<' in text
    assert 'data-stat="users">2<' in text
    assert 'data-stat="categories">6<' in text
    assert ref_one in text
    assert "Wrong amount on my bill" in text


def test_admin_manage_complaints_search_and_filters(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    tech = category_id("Technical Support")
    ref_tech, _ = submit_complaint_via_form(
        client, tech, subject="Printer is not working in the lab"
    )
    client.post("/logout")

    register_user(full_name="Other Person", email="other@example.com", mobile="9111111111")
    login_user(email="other@example.com")
    ref_bill, _ = submit_complaint_via_form(
        client, category_id("Billing"), subject="Wrong amount charged on my bill"
    )
    client.post("/logout")

    billing = category_id("Billing")
    tech_pk = complaint_id_of(query, ref_tech)
    bill_pk = complaint_id_of(query, ref_bill)

    register_admin()
    login_admin()
    admin_update(client, tech_pk, "Under Review", tech, remarks="Assigned to support.")

    # No filters: both complaints
    text = client.get("/admin/complaints").get_data(as_text=True)
    assert ref_tech in text and ref_bill in text

    # Search by exact reference number
    text = client.get("/admin/complaints?q=" + ref_tech).get_data(as_text=True)
    assert ref_tech in text and ref_bill not in text

    # Search by subject text
    text = client.get("/admin/complaints?q=Printer").get_data(as_text=True)
    assert ref_tech in text and ref_bill not in text

    # Search by user name
    text = client.get("/admin/complaints?q=Other+Person").get_data(as_text=True)
    assert ref_bill in text and ref_tech not in text

    # Filter by category
    text = client.get("/admin/complaints?category=%d" % billing).get_data(as_text=True)
    assert ref_bill in text and ref_tech not in text

    # Filter by status
    text = client.get("/admin/complaints?status=Under+Review").get_data(as_text=True)
    assert ref_tech in text and ref_bill not in text

    text = client.get("/admin/complaints?status=Submitted").get_data(as_text=True)
    assert ref_bill in text and ref_tech not in text

    # Combined filters with no match
    text = client.get("/admin/complaints?q=Printer&status=Resolved").get_data(as_text=True)
    assert "No complaints match your search" in text

    # LIKE wildcards in the search text are treated literally
    text = client.get("/admin/complaints?q=%25").get_data(as_text=True)
    assert "No complaints match your search" in text


def test_admin_complaint_details_unknown_id_gives_404(
    client, register_admin, login_admin
):
    register_admin()
    login_admin()
    assert client.get("/admin/complaints/999999").status_code == 404


# ---------------------------------------------------------------------------
# Admin: categories
# ---------------------------------------------------------------------------

def test_category_add_edit_and_delete(client, register_admin, login_admin, query):
    register_admin()
    login_admin()

    # Add
    resp = client.post(
        "/admin/categories",
        data={"category_name": "Hostel Maintenance", "description": "Lights and doors", "submit": "Add category"},
        follow_redirects=True,
    )
    assert "Category added successfully" in resp.get_data(as_text=True)
    rows = query("SELECT * FROM categories WHERE category_name = %s", ("Hostel Maintenance",))
    assert len(rows) == 1
    new_id = rows[0]["id"]
    assert rows[0]["description"] == "Lights and doors"

    # Duplicate (different letter case) is rejected
    resp = client.post(
        "/admin/categories",
        data={"category_name": "hostel maintenance", "description": "Again", "submit": "Add category"},
    )
    assert resp.status_code == 200
    assert "already exists" in resp.get_data(as_text=True)
    assert len(query("SELECT id FROM categories WHERE category_name = %s", ("Hostel Maintenance",))) == 1

    # Empty name is rejected
    resp = client.post(
        "/admin/categories",
        data={"category_name": "   ", "description": "", "submit": "Add category"},
    )
    assert "Please enter a category name" in resp.get_data(as_text=True)

    # Edit
    resp = client.post(
        "/admin/categories/%d/edit" % new_id,
        data={"category_name": "Hostel & Maintenance", "description": "Updated description", "submit": "Add category"},
        follow_redirects=True,
    )
    assert "Category updated successfully" in resp.get_data(as_text=True)
    row = query("SELECT * FROM categories WHERE id = %s", (new_id,))[0]
    assert row["category_name"] == "Hostel & Maintenance"
    assert row["description"] == "Updated description"

    # Edit to an existing name is rejected
    resp = client.post(
        "/admin/categories/%d/edit" % new_id,
        data={"category_name": "Billing", "description": "", "submit": "Add category"},
        follow_redirects=True,
    )
    assert "already exists" in resp.get_data(as_text=True)
    assert query("SELECT category_name FROM categories WHERE id = %s", (new_id,))[0]["category_name"] == "Hostel & Maintenance"

    # Delete an unused category
    resp = client.post("/admin/categories/%d/delete" % new_id, follow_redirects=True)
    assert "deleted successfully" in resp.get_data(as_text=True)
    assert query("SELECT id FROM categories WHERE id = %s", (new_id,)) == []


def test_category_in_use_cannot_be_deleted(
    client, register_user, login_user, category_id, register_admin, login_admin, query
):
    register_user()
    login_user()
    tech = category_id("Technical Support")
    submit_complaint_via_form(client, tech)
    client.post("/logout")

    register_admin()
    login_admin()
    resp = client.post("/admin/categories/%d/delete" % tech, follow_redirects=True)
    assert "cannot be deleted" in resp.get_data(as_text=True)
    assert query("SELECT id FROM categories WHERE id = %s", (tech,)) != []

    assert client.post("/admin/categories/999999/delete").status_code == 404
    assert client.post("/admin/categories/999999/edit", data={"category_name": "X"}).status_code == 404


# ---------------------------------------------------------------------------
# Role-based access control
# ---------------------------------------------------------------------------

def test_user_cannot_open_admin_pages(
    client, register_user, login_user, category_id, query
):
    register_user()
    login_user()
    cat = category_id("Technical Support")
    ref, _ = submit_complaint_via_form(client, cat)
    complaint_pk = complaint_id_of(query, ref)

    for path in ("/admin/dashboard", "/admin/complaints", "/admin/categories",
                 "/admin/complaints/%d" % complaint_pk):
        assert client.get(path).status_code == 403, path

    resp = client.post(
        "/admin/complaints/%d" % complaint_pk,
        data={"status": "Closed", "category_id": str(cat), "admin_remarks": "hack",
              "resolution_details": "hack", "submit": "Save changes"},
    )
    assert resp.status_code == 403

    resp = client.post(
        "/admin/categories",
        data={"category_name": "Hacked", "description": "x", "submit": "Add category"},
    )
    assert resp.status_code == 403

    # Nothing was changed
    row = query("SELECT status FROM complaints WHERE id = %s", (complaint_pk,))[0]
    assert row["status"] == "Submitted"
    assert query("SELECT id FROM categories WHERE category_name = %s", ("Hacked",)) == []
    assert len(history_of(query, complaint_pk)) == 1


def test_admin_cannot_use_user_pages(client, register_admin, login_admin):
    register_admin()
    login_admin()
    for path in ("/dashboard", "/profile", "/complaints/new", "/track"):
        assert client.get(path).status_code == 403, path

    resp = client.post(
        "/complaints/new",
        data={"subject": "Admin complaint", "category_id": "1",
              "description": DEFAULT_DESCRIPTION, "submit": "Submit complaint"},
    )
    assert resp.status_code == 403


def test_admin_pages_work_for_admin(
    client, register_admin, login_admin, category_id, query
):
    register_admin()
    login_admin()
    for path in ("/admin/dashboard", "/admin/complaints", "/admin/categories"):
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert "Admin" in resp.get_data(as_text=True)
