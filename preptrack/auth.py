import hashlib
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .errors import ApiError
from .validation import Field, json_body, validate

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")

TOKEN_TTL = timedelta(days=30)

CREDENTIALS = {
    "email": Field(str, max_length=254, check=lambda v: "@" in v and "." in v.split("@")[-1],
                   check_message="must be a valid email address"),
    "password": Field(str, max_length=128, check=lambda v: len(v) >= 8,
                      check_message="must be at least 8 characters"),
}


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _issue_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (_now() + TOKEN_TTL).isoformat()
    db = get_db()
    db.execute("INSERT INTO tokens (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
               (_hash_token(token), user_id, expires))
    db.commit()
    return token


def login_required(view):
    """Require a valid 'Authorization: Bearer <token>' header and set g.user_id."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise ApiError(401, "unauthorized", "Missing or malformed Authorization header")
        row = get_db().execute(
            "SELECT user_id, expires_at FROM tokens WHERE token_hash = ?", (_hash_token(token),)
        ).fetchone()
        if row is None or datetime.fromisoformat(row["expires_at"]) <= _now():
            raise ApiError(401, "unauthorized", "Invalid or expired token")
        g.user_id = row["user_id"]
        g.token_hash = _hash_token(token)
        return view(*args, **kwargs)

    return wrapped


@bp.post("/register")
def register():
    data = validate(json_body(), CREDENTIALS)
    db = get_db()
    try:
        cur = db.execute("INSERT INTO users (email, password_hash) VALUES (?, ?)",
                         (data["email"].lower(), generate_password_hash(data["password"])))
        db.commit()
    except sqlite3.IntegrityError:
        raise ApiError(409, "email_taken", "An account with this email already exists") from None
    return jsonify(token=_issue_token(cur.lastrowid)), 201


@bp.post("/login")
def login():
    limiter = current_app.extensions["login_limiter"]
    key = request.remote_addr or "unknown"
    if not limiter.allow(key):
        raise ApiError(429, "too_many_requests", "Too many login attempts. Try again later.",
                       retry_after=limiter.retry_after(key))
    data = validate(json_body(), {"email": Field(str), "password": Field(str)})
    user = get_db().execute("SELECT id, password_hash FROM users WHERE email = ?",
                            (data["email"].lower(),)).fetchone()
    # Same error for unknown email and wrong password, so attackers can't probe which emails exist.
    if user is None or not check_password_hash(user["password_hash"], data["password"]):
        raise ApiError(401, "invalid_credentials", "Email or password is incorrect")
    return jsonify(token=_issue_token(user["id"]))


@bp.post("/logout")
@login_required
def logout():
    db = get_db()
    db.execute("DELETE FROM tokens WHERE token_hash = ?", (g.token_hash,))
    db.commit()
    return "", 204


@bp.get("/me")
@login_required
def me():
    user = get_db().execute("SELECT id, email, created_at FROM users WHERE id = ?", (g.user_id,)).fetchone()
    return jsonify(dict(user))
