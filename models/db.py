"""MySQL connection helpers for OCMS.

The project talks to MySQL through PyMySQL with parameterized SQL only
(`%s` placeholders). No ORM is used.

One connection is opened per Flask application context (one per request) and
closed automatically when the context ends.
"""
from contextlib import contextmanager

import pymysql
from flask import current_app, g
from pymysql.cursors import DictCursor

CONNECTION_ERROR_MESSAGE = (
    "Could not connect to the MySQL database. Check that the MySQL server is "
    "running and that the DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and DB_NAME "
    "values in your .env file are correct."
)


class DatabaseError(Exception):
    """The database is unreachable or a query failed."""


class ConstraintError(DatabaseError):
    """A query broke a database constraint (duplicate key or foreign key)."""


def get_db():
    """Return the PyMySQL connection for the current application context."""
    if "db" not in g:
        cfg = current_app.config
        try:
            g.db = pymysql.connect(
                host=cfg["DB_HOST"],
                port=int(cfg["DB_PORT"]),
                user=cfg["DB_USER"],
                password=cfg["DB_PASSWORD"],
                database=cfg["DB_NAME"],
                charset="utf8mb4",
                cursorclass=DictCursor,
                autocommit=False,
                connect_timeout=5,
                read_timeout=15,
                write_timeout=15,
            )
        except pymysql.MySQLError as exc:
            raise DatabaseError(CONNECTION_ERROR_MESSAGE) from exc
    return g.db


def close_db(exc=None):
    """Close the connection at the end of the application context."""
    db = g.pop("db", None)
    if db is None:
        return
    try:
        if exc is not None or getattr(db, "open", False):
            try:
                db.rollback()
            except pymysql.MySQLError:
                pass
    finally:
        try:
            db.close()
        except pymysql.MySQLError:
            pass


def init_app(app):
    """Register the teardown hook on the Flask app."""
    app.teardown_appcontext(close_db)


def _rollback(conn):
    try:
        conn.rollback()
    except pymysql.MySQLError:
        pass


def _translate_error(exc):
    """Convert a PyMySQL error into a DatabaseError subclass."""
    if isinstance(exc, pymysql.err.IntegrityError):
        return ConstraintError("The change conflicts with an existing record.")
    if isinstance(exc, pymysql.err.OperationalError) and exc.args and exc.args[0] in (2003, 2006, 2013):
        return DatabaseError(CONNECTION_ERROR_MESSAGE)
    return DatabaseError("A database error occurred. Please try again.")


def query_one(sql, params=()):
    """Run a SELECT and return the first row as a dict, or None."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()
    except pymysql.MySQLError as exc:
        _rollback(conn)
        raise _translate_error(exc) from exc


def query_all(sql, params=()):
    """Run a SELECT and return all rows as a list of dicts."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())
    except pymysql.MySQLError as exc:
        _rollback(conn)
        raise _translate_error(exc) from exc


def execute(sql, params=()):
    """Run an INSERT/UPDATE/DELETE, commit it, and return lastrowid."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            last_id = cur.lastrowid
        conn.commit()
        return last_id
    except pymysql.MySQLError as exc:
        _rollback(conn)
        raise _translate_error(exc) from exc


@contextmanager
def transaction():
    """Yield a cursor inside one transaction.

    Commit on success. Roll back on any error.
    """
    conn = get_db()
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except pymysql.MySQLError as exc:
        _rollback(conn)
        raise _translate_error(exc) from exc
    except Exception:
        _rollback(conn)
        raise
