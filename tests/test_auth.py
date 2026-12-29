"""Tests for registration, login/logout, admin login, profile and access control."""
from werkzeug.security import check_password_hash


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

def test_register_page_loads(client):
    resp = client.get("/register")
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert "Create your account" in text
    assert 'name="email"' in text


def test_register_creates_user_with_hashed_password(client, register_user, query):
    resp = register_user()
    assert resp.status_code == 200
    assert "Registration successful" in resp.get_data(as_text=True)

    rows = query("SELECT * FROM users WHERE email = %s", ("test@example.com",))
    assert len(rows) == 1
    user = rows[0]
    assert user["full_name"] == "Test User"
    assert user["mobile"] == "9876543210"
    assert user["role"] == "user"
    assert user["password_hash"] != "Password1"
    assert "Password1" not in user["password_hash"]
    assert check_password_hash(user["password_hash"], "Password1")


def test_register_rejects_duplicate_email(client, register_user, query):
    register_user()
    # Same email in a different letter case must also be rejected.
    resp = register_user(full_name="Second User", email="TEST@Example.com")
    assert resp.status_code == 200
    assert "already exists" in resp.get_data(as_text=True)
    rows = query("SELECT id FROM users")
    assert len(rows) == 1


def test_register_validates_fields(client, register_user, query):
    # Passwords do not match
    resp = register_user(password="Password1", confirm="Password2")
    assert "Passwords do not match" in resp.get_data(as_text=True)

    # Invalid email
    resp = register_user(email="not-an-email")
    assert "valid email address" in resp.get_data(as_text=True)

    # Invalid mobile number
    resp = register_user(mobile="12345")
    assert "10-digit mobile number" in resp.get_data(as_text=True)

    # Weak password
    resp = register_user(password="abcdefgh", confirm="abcdefgh")
    assert "at least one letter and one number" in resp.get_data(as_text=True)

    # Short password
    resp = register_user(password="abc1", confirm="abc1")
    assert "between 8 and 64" in resp.get_data(as_text=True)

    # Empty full name
    resp = register_user(full_name="")
    assert "enter your full name" in resp.get_data(as_text=True)

    assert query("SELECT id FROM users") == []


# ---------------------------------------------------------------------------
# User login / logout
# ---------------------------------------------------------------------------

def test_login_and_logout(client, register_user, login_user):
    register_user()

    resp = login_user()
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Welcome back, Test User" in text
    assert "Welcome, Test User" in text  # user dashboard

    with client.session_transaction() as sess:
        assert sess["role"] == "user"
        assert sess["user_id"]

    resp = client.post("/logout", follow_redirects=True)
    assert "You have been logged out" in resp.get_data(as_text=True)

    with client.session_transaction() as sess:
        assert "user_id" not in sess

    resp = client.get("/dashboard")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_login_rejects_wrong_password(client, register_user, login_user):
    register_user()
    resp = login_user(password="WrongPass1")
    assert resp.status_code == 200
    assert "Invalid email or password" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_rejects_unknown_email(client, login_user):
    resp = login_user(email="nobody@example.com")
    assert "Invalid email or password" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_user_login_rejects_admin_account(client, register_admin, login_user):
    register_admin()
    resp = login_user(email="admin@example.com", password="AdminPass1")
    assert resp.status_code == 200
    assert "Administrators must use the Admin Login page" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


# ---------------------------------------------------------------------------
# Admin login / logout
# ---------------------------------------------------------------------------

def test_admin_login_page_loads(client):
    resp = client.get("/admin/login")
    assert resp.status_code == 200
    assert "Admin Login" in resp.get_data(as_text=True)


def test_admin_login_success(client, register_admin, login_admin):
    register_admin()
    resp = login_admin()
    text = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Welcome to the admin panel" in text
    assert "Admin Dashboard" in text
    with client.session_transaction() as sess:
        assert sess["role"] == "admin"


def test_admin_login_rejects_wrong_password(client, register_admin, login_admin):
    register_admin()
    resp = login_admin(password="WrongPass1")
    assert "Invalid email or password" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_admin_login_rejects_normal_user(client, register_user, login_admin):
    register_user()
    resp = login_admin(email="test@example.com", password="Password1")
    assert resp.status_code == 200
    assert "normal user account" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_admin_logout(client, register_admin, login_admin):
    register_admin()
    login_admin()
    resp = client.post("/admin/logout", follow_redirects=True)
    assert "You have been logged out" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


# ---------------------------------------------------------------------------
# Login required
# ---------------------------------------------------------------------------

def test_user_pages_require_login(client):
    for path in ("/dashboard", "/profile", "/complaints/new", "/track"):
        resp = client.get(path)
        assert resp.status_code == 302, path
        assert "/login" in resp.headers["Location"], path


def test_admin_pages_require_login(client):
    for path in ("/admin/dashboard", "/admin/complaints", "/admin/categories"):
        resp = client.get(path)
        assert resp.status_code == 302, path
        assert "/admin/login" in resp.headers["Location"], path

    resp = client.post("/admin/categories", data={"category_name": "No Login"})
    assert resp.status_code == 302
    assert "/admin/login" in resp.headers["Location"]


def test_login_ignores_external_next_url(client, register_user):
    register_user()
    resp = client.post(
        "/login",
        data={
            "email": "test@example.com",
            "password": "Password1",
            "next": "https://evil.example.com/phish",
            "submit": "Login",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/dashboard")


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def test_update_profile(client, register_user, login_user, query):
    register_user()
    login_user()

    resp = client.post(
        "/profile",
        data={"full_name": "Test User Updated", "mobile": "9123456789", "submit": "Save profile"},
        follow_redirects=True,
    )
    assert "Profile updated successfully" in resp.get_data(as_text=True)

    row = query("SELECT full_name, mobile FROM users WHERE email = %s", ("test@example.com",))[0]
    assert row["full_name"] == "Test User Updated"
    assert row["mobile"] == "9123456789"

    with client.session_transaction() as sess:
        assert sess["full_name"] == "Test User Updated"


def test_update_profile_validates_mobile(client, register_user, login_user, query):
    register_user()
    login_user()
    resp = client.post(
        "/profile",
        data={"full_name": "Test User", "mobile": "abc", "submit": "Save profile"},
    )
    assert resp.status_code == 200
    assert "10-digit mobile number" in resp.get_data(as_text=True)
    row = query("SELECT mobile FROM users WHERE email = %s", ("test@example.com",))[0]
    assert row["mobile"] == "9876543210"


def test_change_password(client, register_user, login_user, query):
    register_user()
    login_user()

    # Wrong current password
    resp = client.post(
        "/profile/password",
        data={
            "current_password": "WrongPass1",
            "new_password": "NewPass123",
            "confirm_password": "NewPass123",
            "submit": "Change password",
        },
    )
    assert "current password is incorrect" in resp.get_data(as_text=True)

    # Correct current password
    resp = client.post(
        "/profile/password",
        data={
            "current_password": "Password1",
            "new_password": "NewPass123",
            "confirm_password": "NewPass123",
            "submit": "Change password",
        },
        follow_redirects=True,
    )
    assert "Password changed successfully" in resp.get_data(as_text=True)

    client.post("/logout")
    assert "Invalid email or password" in login_user(password="Password1").get_data(as_text=True)
    assert "Welcome back" in login_user(password="NewPass123").get_data(as_text=True)


# ---------------------------------------------------------------------------
# CSRF protection
# ---------------------------------------------------------------------------

def test_csrf_token_is_required_when_enabled(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        page = client.get("/register").get_data(as_text=True)
        assert 'name="csrf_token"' in page

        # POST without a token is rejected by Flask-WTF.
        resp = client.post(
            "/login", data={"email": "test@example.com", "password": "Password1"}
        )
        assert resp.status_code == 400
        assert "security token" in resp.get_data(as_text=True)
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
