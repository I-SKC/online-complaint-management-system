"""Shared pytest fixtures for the OCMS test suite.

The tests run against a real MySQL server. They use a separate test database
(`online_complaint_management_test` by default) so the normal app database is
never touched. Connection settings come from `.env` (DB_HOST, DB_PORT, DB_USER,
DB_PASSWORD). Override the test database name with TEST_DB_NAME.

If MySQL is not reachable, the tests are skipped with a clear message.
"""
import os
import pathlib
import sys

import pymysql
import pytest
from dotenv import load_dotenv
from pymysql.cursors import DictCursor

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

APP_DB_NAME = os.getenv("DB_NAME", "online_complaint_management")
TEST_DB_NAME = os.getenv("TEST_DB_NAME", "online_complaint_management_test")
DB_SETTINGS = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
}
TABLES = ("complaint_history", "complaints", "categories", "users")


def _schema_statements():
    """Split database.sql into single SQL statements."""
    sql = (ROOT_DIR / "database.sql").read_text(encoding="utf-8")
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]


@pytest.fixture(scope="session")
def mysql_server():
    """Create the test database and schema. Skip the tests when MySQL is down."""
    if TEST_DB_NAME == APP_DB_NAME:
        raise pytest.UsageError(
            "TEST_DB_NAME must be different from DB_NAME so the app database is not changed."
        )

    try:
        server = pymysql.connect(
            charset="utf8mb4", connect_timeout=5, autocommit=True, **DB_SETTINGS
        )
    except pymysql.MySQLError as exc:
        pytest.skip(
            "MySQL is not reachable at %s:%s (%s). Start MySQL and set DB_* in .env "
            "to run the tests." % (DB_SETTINGS["host"], DB_SETTINGS["port"], exc)
        )

    with server.cursor() as cur:
        cur.execute(
            "CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4 "
            "COLLATE utf8mb4_unicode_ci" % TEST_DB_NAME
        )

    conn = pymysql.connect(
        database=TEST_DB_NAME,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
        **DB_SETTINGS
    )
    for statement in _schema_statements():
        upper = statement.upper()
        if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
            continue
        with conn.cursor() as cur:
            cur.execute(statement)

    yield conn

    conn.close()
    with server.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS `%s`" % TEST_DB_NAME)
    server.close()


@pytest.fixture(autouse=True)
def fresh_database(mysql_server):
    """Empty all tables and re-insert the sample categories before every test."""
    seeds = [s for s in _schema_statements() if s.upper().startswith("INSERT")]
    with mysql_server.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        for table in TABLES:
            cur.execute("TRUNCATE TABLE `%s`" % table)
        cur.execute("SET FOREIGN_KEY_CHECKS = 1")
        for statement in seeds:
            cur.execute(statement)
    yield


@pytest.fixture
def app(mysql_server, fresh_database):
    """Flask app configured for testing against the test database."""
    from app import create_app

    application = create_app()
    application.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,  # CSRF is checked in its own test
        SECRET_KEY="test-secret-key",
        DB_NAME=TEST_DB_NAME,
    )
    return application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def query(app):
    """Run a SELECT against the test database from inside a test."""

    def _query(sql, params=()):
        with app.app_context():
            from models import db

            return db.query_all(sql, params)

    return _query


@pytest.fixture
def run_sql(app):
    """Run an INSERT/UPDATE/DELETE against the test database from inside a test."""

    def _run(sql, params=()):
        with app.app_context():
            from models import db

            return db.execute(sql, params)

    return _run


@pytest.fixture
def category_id(query):
    """Return the id of a seeded category by name."""

    def _category_id(name="Technical Support"):
        rows = query("SELECT id FROM categories WHERE category_name = %s", (name,))
        assert rows, "Seed category %r is missing" % name
        return rows[0]["id"]

    return _category_id


@pytest.fixture
def register_user(client):
    """Submit the registration form and return the response."""

    def _register(
        full_name="Test User",
        email="test@example.com",
        mobile="9876543210",
        password="Password1",
        confirm=None,
    ):
        return client.post(
            "/register",
            data={
                "full_name": full_name,
                "email": email,
                "mobile": mobile,
                "password": password,
                "confirm_password": password if confirm is None else confirm,
                "submit": "Create account",
            },
            follow_redirects=True,
        )

    return _register


@pytest.fixture
def login_user(client):
    """Submit the user login form and return the response."""

    def _login(email="test@example.com", password="Password1"):
        return client.post(
            "/login",
            data={"email": email, "password": password, "submit": "Login"},
            follow_redirects=True,
        )

    return _login


@pytest.fixture
def register_admin(app):
    """Insert an admin account directly through the user model."""

    def _create(
        full_name="Admin User",
        email="admin@example.com",
        mobile="9000000001",
        password="AdminPass1",
    ):
        with app.app_context():
            from models import user as user_model

            return user_model.create_user(full_name, email, mobile, password, role="admin")

    return _create


@pytest.fixture
def login_admin(client):
    """Submit the admin login form and return the response."""

    def _login(email="admin@example.com", password="AdminPass1"):
        return client.post(
            "/admin/login",
            data={"email": email, "password": password, "submit": "Login"},
            follow_redirects=True,
        )

    return _login
