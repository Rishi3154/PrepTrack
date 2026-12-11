import sqlite3

from flask import Blueprint, g, jsonify, request

from .. import sm2
from ..auth import login_required
from ..clock import today
from ..db import get_db
from ..errors import ApiError, not_found
from ..validation import Field, is_http_url, json_body, pagination, validate

bp = Blueprint("problems", __name__, url_prefix="/api/v1")

DIFFICULTIES = ("easy", "medium", "hard")

PROBLEM_FIELDS = {
    "title": Field(str, max_length=200),
    "url": Field(str, required=False, max_length=500, check=is_http_url,
                 check_message="must start with http:// or https://"),
    "pattern": Field(str, max_length=60),
    "difficulty": Field(str, choices=DIFFICULTIES),
}

ATTEMPT_FIELDS = {
    "quality": Field(int, min_value=0, max_value=5),
    "minutes": Field(int, min_value=0, max_value=600),
    "solved": Field(bool),
    "notes": Field(str, required=False, max_length=2000),
}


def _normalize_pattern(pattern: str) -> str:
    return " ".join(pattern.lower().split())


def _get_owned_problem(problem_id: int) -> sqlite3.Row:
    row = get_db().execute("SELECT * FROM problems WHERE id = ? AND user_id = ?",
                           (problem_id, g.user_id)).fetchone()
    if row is None:
        raise not_found("Problem")
    return row


@bp.post("/problems")
@login_required
def create_problem():
    data = validate(json_body(), PROBLEM_FIELDS)
    data["pattern"] = _normalize_pattern(data["pattern"])
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO problems (user_id, title, url, pattern, difficulty, due_on) VALUES (?, ?, ?, ?, ?, ?)",
            (g.user_id, data["title"], data.get("url"), data["pattern"], data["difficulty"], today().isoformat()),
        )
        db.commit()
    except sqlite3.IntegrityError:
        raise ApiError(409, "duplicate", "You already track a problem with this title") from None
    return jsonify(dict(_get_owned_problem(cur.lastrowid))), 201


@bp.get("/problems")
@login_required
def list_problems():
    limit, offset = pagination()
    clauses, params = ["user_id = ?"], [g.user_id]
    if pattern := request.args.get("pattern"):
        clauses.append("pattern = ?")
        params.append(_normalize_pattern(pattern))
    if difficulty := request.args.get("difficulty"):
        if difficulty not in DIFFICULTIES:
            raise ApiError(400, "validation_error", f"'difficulty' must be one of: {', '.join(DIFFICULTIES)}")
        clauses.append("difficulty = ?")
        params.append(difficulty)
    where = " AND ".join(clauses)
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM problems WHERE {where}", params).fetchone()[0]
    rows = db.execute(f"SELECT * FROM problems WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                      [*params, limit, offset]).fetchall()
    return jsonify(items=[dict(r) for r in rows], total=total, limit=limit, offset=offset)


@bp.get("/problems/<int:problem_id>")
@login_required
def get_problem(problem_id: int):
    problem = dict(_get_owned_problem(problem_id))
    attempts = get_db().execute("SELECT * FROM attempts WHERE problem_id = ? ORDER BY attempted_on DESC, id DESC",
                                (problem_id,)).fetchall()
    problem["attempts"] = [{**dict(a), "solved": bool(a["solved"])} for a in attempts]
    return jsonify(problem)


@bp.patch("/problems/<int:problem_id>")
@login_required
def update_problem(problem_id: int):
    _get_owned_problem(problem_id)
    data = validate(json_body(), PROBLEM_FIELDS, partial=True)
    if "pattern" in data:
        data["pattern"] = _normalize_pattern(data["pattern"])
    assignments = ", ".join(f"{column} = ?" for column in data)  # column names come from PROBLEM_FIELDS only
    db = get_db()
    try:
        db.execute(f"UPDATE problems SET {assignments} WHERE id = ?", [*data.values(), problem_id])
        db.commit()
    except sqlite3.IntegrityError:
        raise ApiError(409, "duplicate", "You already track a problem with this title") from None
    return jsonify(dict(_get_owned_problem(problem_id)))


@bp.delete("/problems/<int:problem_id>")
@login_required
def delete_problem(problem_id: int):
    _get_owned_problem(problem_id)
    db = get_db()
    db.execute("DELETE FROM problems WHERE id = ?", (problem_id,))
    db.commit()
    return "", 204


@bp.post("/problems/<int:problem_id>/attempts")
@login_required
def log_attempt(problem_id: int):
    """Record an attempt and reschedule the problem with SM-2.

    quality: 0-5 self-rating of recall (0 = blank, 3 = solved with effort, 5 = instant).
    An unsolved attempt is capped at quality 2, so it always counts as a failed recall.
    """
    problem = _get_owned_problem(problem_id)
    data = validate(json_body(), ATTEMPT_FIELDS)
    quality = data["quality"] if data["solved"] else min(data["quality"], 2)

    state = sm2.next_state(
        sm2.ReviewState(problem["ease"], problem["interval_days"], problem["repetitions"]), quality
    )
    reviewed_on = today()
    due_on = sm2.due_date(reviewed_on, state)

    db = get_db()
    with db:  # one transaction: the attempt and the new schedule are saved together or not at all
        cur = db.execute(
            """INSERT INTO attempts (problem_id, attempted_on, quality, minutes, solved, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (problem_id, reviewed_on.isoformat(), quality, data["minutes"], int(data["solved"]),
             data.get("notes")),
        )
        db.execute(
            "UPDATE problems SET ease = ?, interval_days = ?, repetitions = ?, due_on = ? WHERE id = ?",
            (state.ease, state.interval_days, state.repetitions, due_on.isoformat(), problem_id),
        )
    return jsonify(attempt_id=cur.lastrowid, quality=quality, problem=dict(_get_owned_problem(problem_id))), 201


@bp.get("/reviews/today")
@login_required
def reviews_today():
    """Problems due today or overdue, most overdue first, then hardest (lowest ease) first."""
    limit, offset = pagination()
    rows = get_db().execute(
        """SELECT *, CAST(julianday(?) - julianday(due_on) AS INTEGER) AS days_overdue
           FROM problems WHERE user_id = ? AND due_on <= ?
           ORDER BY due_on ASC, ease ASC, id ASC LIMIT ? OFFSET ?""",
        (today().isoformat(), g.user_id, today().isoformat(), limit, offset),
    ).fetchall()
    return jsonify(date=today().isoformat(), items=[dict(r) for r in rows])
