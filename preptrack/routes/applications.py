import itertools

from flask import Blueprint, g, jsonify, request

from ..auth import login_required
from ..clock import today
from ..db import get_db
from ..errors import ApiError, not_found
from ..validation import Field, is_iso_date, json_body, pagination, validate

bp = Blueprint("applications", __name__, url_prefix="/api/v1")

# Ordered funnel stages, then the two terminal outcomes that can happen at any point.
FUNNEL = ("applied", "online_assessment", "interview", "offer")
STAGES = FUNNEL + ("rejected", "withdrawn")

APPLICATION_FIELDS = {
    "company": Field(str, max_length=120),
    "role": Field(str, max_length=120),
    "stage": Field(str, required=False, choices=STAGES),
    "applied_on": Field(str, required=False, check=is_iso_date, check_message="must be a date like 2027-01-05"),
    "notes": Field(str, required=False, max_length=2000),
}


def _get_owned(app_id: int) -> dict:
    row = get_db().execute("SELECT * FROM applications WHERE id = ? AND user_id = ?",
                           (app_id, g.user_id)).fetchone()
    if row is None:
        raise not_found("Application")
    return dict(row)


@bp.post("/applications")
@login_required
def create_application():
    data = validate(json_body(), APPLICATION_FIELDS)
    stage = data.get("stage", "applied")
    applied_on = data.get("applied_on", today().isoformat())
    db = get_db()
    with db:
        cur = db.execute(
            "INSERT INTO applications (user_id, company, role, stage, applied_on, notes) VALUES (?, ?, ?, ?, ?, ?)",
            (g.user_id, data["company"], data["role"], stage, applied_on, data.get("notes")),
        )
        db.execute("INSERT INTO application_events (application_id, stage, changed_on) VALUES (?, ?, ?)",
                   (cur.lastrowid, stage, today().isoformat()))
    return jsonify(_get_owned(cur.lastrowid)), 201


@bp.get("/applications")
@login_required
def list_applications():
    limit, offset = pagination()
    clauses, params = ["user_id = ?"], [g.user_id]
    if stage := request.args.get("stage"):
        if stage not in STAGES:
            raise ApiError(400, "validation_error", f"'stage' must be one of: {', '.join(STAGES)}")
        clauses.append("stage = ?")
        params.append(stage)
    rows = get_db().execute(
        f"SELECT * FROM applications WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return jsonify(items=[dict(r) for r in rows])


@bp.patch("/applications/<int:app_id>")
@login_required
def update_application(app_id: int):
    current = _get_owned(app_id)
    data = validate(json_body(), APPLICATION_FIELDS, partial=True)
    db = get_db()
    with db:
        assignments = ", ".join(f"{column} = ?" for column in data)
        db.execute(f"UPDATE applications SET {assignments}, updated_at = datetime('now') WHERE id = ?",
                   [*data.values(), app_id])
        if "stage" in data and data["stage"] != current["stage"]:
            db.execute("INSERT INTO application_events (application_id, stage, changed_on) VALUES (?, ?, ?)",
                       (app_id, data["stage"], today().isoformat()))
    return jsonify(_get_owned(app_id))


@bp.delete("/applications/<int:app_id>")
@login_required
def delete_application(app_id: int):
    _get_owned(app_id)
    db = get_db()
    db.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    db.commit()
    return "", 204


@bp.get("/applications/pipeline")
@login_required
def pipeline():
    """Funnel view: how many applications ever reached each stage, and conversion between stages.

    Uses the stage history, so an application rejected after an interview still counts as reaching 'interview'.
    """
    db = get_db()
    current = dict(db.execute(
        "SELECT stage, COUNT(*) FROM applications WHERE user_id = ? GROUP BY stage", (g.user_id,)).fetchall())
    furthest = db.execute(
        """SELECT e.application_id, e.stage FROM application_events e
           JOIN applications a ON a.id = e.application_id WHERE a.user_id = ?""",
        (g.user_id,),
    ).fetchall()

    reached_index: dict[int, int] = {}
    for app_id, stage in furthest:
        if stage in FUNNEL:
            reached_index[app_id] = max(reached_index.get(app_id, 0), FUNNEL.index(stage))
    reached = {stage: sum(1 for i in reached_index.values() if i >= n) for n, stage in enumerate(FUNNEL)}

    conversion = {}
    for prev, nxt in itertools.pairwise(FUNNEL):
        conversion[f"{prev}_to_{nxt}"] = round(reached[nxt] / reached[prev], 3) if reached[prev] else None

    return jsonify(
        total=sum(current.values()),
        current_by_stage={s: current.get(s, 0) for s in STAGES},
        reached=reached,
        conversion=conversion,
    )
