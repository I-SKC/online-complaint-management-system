"""Access-control decorators and session helpers for OCMS.

Roles:
    user  - access to the user dashboard, complaints and profile
    admin - access to the admin area under /admin

Rules:
    * not logged in + user page   -> redirect to /login
    * not logged in + admin page  -> redirect to /admin/login
    * user on an admin page       -> 403
    * admin on a user-only page   -> 403
"""
from functools import wraps
from urllib.parse import urlsplit

from flask import abort, flash, redirect, request, session, url_for


def current_user():
    """The logged-in user taken from the session, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return {
        "id": user_id,
        "full_name": session.get("full_name", ""),
        "role": session.get("role", "user"),
    }


def safe_next_url(target):
    """Return `target` only when it is a local path (blocks open redirects)."""
    if not target or not isinstance(target, str):
        return None
    target = target.strip()
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    return target


def _current_path():
    if request.method == "GET" and request.query_string:
        return request.full_path
    return request.path


def login_required(view):
    """User pages: a logged-in user of any role may continue."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=_current_path()))
        return view(*args, **kwargs)

    return wrapped


def user_required(view):
    """User-only pages: must be logged in with role 'user'."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=_current_path()))
        if user["role"] != "user":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """Admin-only pages: must be logged in with role 'admin'."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please log in with an administrator account to continue.", "warning")
            return redirect(url_for("admin_auth.admin_login", next=_current_path()))
        if user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped
