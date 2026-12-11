from flask import Blueprint, g, jsonify

from ..auth import login_required
from ..db import get_db
from ..errors import ApiError, not_found
from ..validation import Field, json_body, validate

bp = Blueprint("stories", __name__, url_prefix="/api/v1")

# Amazon's 16 Leadership Principles.
PRINCIPLES = (
    "Customer Obsession",
    "Ownership",
    "Invent and Simplify",
    "Are Right, A Lot",
    "Learn and Be Curious",
    "Hire and Develop the Best",
    "Insist on the Highest Standards",
    "Think Big",
    "Bias for Action",
    "Frugality",
    "Earn Trust",
    "Dive Deep",
    "Have Backbone; Disagree and Commit",
    "Deliver Results",
    "Strive to be Earth's Best Employer",
    "Success and Scale Bring Broad Responsibility",
)

STORY_FIELDS = {
    "title": Field(str, max_length=200),
    "situation": Field(str),
    "task": Field(str),
    "action": Field(str),
    "result": Field(str),
    "principles": Field(list),
}


def _check_principles(principles: list) -> list[str]:
    if not principles:
        raise ApiError(400, "validation_error", "'principles' must list at least one Leadership Principle")
    bad = [p for p in principles if p not in PRINCIPLES]
    if bad:
        raise ApiError(400, "validation_error", f"Unknown principle(s): {', '.join(map(str, bad))}")
    return sorted(set(principles))


def _load_story(story_id: int) -> dict:
    db = get_db()
    row = db.execute("SELECT * FROM stories WHERE id = ? AND user_id = ?", (story_id, g.user_id)).fetchone()
    if row is None:
        raise not_found("Story")
    story = dict(row)
    story["principles"] = [r[0] for r in db.execute(
        "SELECT principle FROM story_principles WHERE story_id = ? ORDER BY principle", (story_id,))]
    return story


@bp.get("/principles")
def list_principles():
    return jsonify(items=list(PRINCIPLES))


@bp.post("/stories")
@login_required
def create_story():
    data = validate(json_body(), STORY_FIELDS)
    principles = _check_principles(data.pop("principles"))
    db = get_db()
    with db:
        cur = db.execute(
            "INSERT INTO stories (user_id, title, situation, task, action, result) VALUES (?, ?, ?, ?, ?, ?)",
            (g.user_id, data["title"], data["situation"], data["task"], data["action"], data["result"]),
        )
        db.executemany("INSERT INTO story_principles (story_id, principle) VALUES (?, ?)",
                       [(cur.lastrowid, p) for p in principles])
    return jsonify(_load_story(cur.lastrowid)), 201


@bp.get("/stories")
@login_required
def list_stories():
    # Two queries total (stories, then all their principles) instead of one query per story.
    db = get_db()
    stories = [dict(r) for r in db.execute(
        "SELECT * FROM stories WHERE user_id = ? ORDER BY id DESC", (g.user_id,))]
    by_id = {s["id"]: {**s, "principles": []} for s in stories}
    for story_id, principle in db.execute(
        """SELECT sp.story_id, sp.principle FROM story_principles sp
           JOIN stories s ON s.id = sp.story_id WHERE s.user_id = ? ORDER BY sp.principle""",
        (g.user_id,),
    ):
        by_id[story_id]["principles"].append(principle)
    return jsonify(items=[by_id[s["id"]] for s in stories])


@bp.get("/stories/<int:story_id>")
@login_required
def get_story(story_id: int):
    return jsonify(_load_story(story_id))


@bp.patch("/stories/<int:story_id>")
@login_required
def update_story(story_id: int):
    _load_story(story_id)
    data = validate(json_body(), STORY_FIELDS, partial=True)
    principles = _check_principles(data.pop("principles")) if "principles" in data else None
    db = get_db()
    with db:
        if data:
            assignments = ", ".join(f"{column} = ?" for column in data)
            db.execute(f"UPDATE stories SET {assignments} WHERE id = ?", [*data.values(), story_id])
        if principles is not None:
            db.execute("DELETE FROM story_principles WHERE story_id = ?", (story_id,))
            db.executemany("INSERT INTO story_principles (story_id, principle) VALUES (?, ?)",
                           [(story_id, p) for p in principles])
    return jsonify(_load_story(story_id))


@bp.delete("/stories/<int:story_id>")
@login_required
def delete_story(story_id: int):
    _load_story(story_id)
    db = get_db()
    db.execute("DELETE FROM stories WHERE id = ?", (story_id,))
    db.commit()
    return "", 204


@bp.get("/stories/coverage")
@login_required
def coverage():
    """How many stories cover each Leadership Principle, and which have none yet."""
    counts = dict(get_db().execute(
        """SELECT sp.principle, COUNT(*) FROM story_principles sp
           JOIN stories s ON s.id = sp.story_id WHERE s.user_id = ? GROUP BY sp.principle""",
        (g.user_id,),
    ).fetchall())
    items = [{"principle": p, "stories": counts.get(p, 0)} for p in PRINCIPLES]
    missing = [i["principle"] for i in items if i["stories"] == 0]
    return jsonify(items=items, missing=missing, covered=len(PRINCIPLES) - len(missing), total=len(PRINCIPLES))
