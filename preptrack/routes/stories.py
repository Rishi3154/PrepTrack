import random

from flask import Blueprint, g, jsonify, request

from ..auth import login_required
from ..behavioral import THEMES
from ..db import get_db
from ..errors import ApiError, not_found
from ..validation import Field, json_body, validate

bp = Blueprint("stories", __name__, url_prefix="/api/v1")

STORY_FIELDS = {
    "title": Field(str, max_length=200),
    "situation": Field(str),
    "task": Field(str),
    "action": Field(str),
    "result": Field(str),
    "themes": Field(list),
}


def _check_themes(themes: list) -> list[str]:
    if not themes:
        raise ApiError(400, "validation_error", "'themes' must list at least one behavioral theme")
    bad = [t for t in themes if t not in THEMES]
    if bad:
        raise ApiError(400, "validation_error", f"Unknown theme(s): {', '.join(map(str, bad))}")
    return sorted(set(themes))


def _load_story(story_id: int) -> dict:
    db = get_db()
    row = db.execute("SELECT * FROM stories WHERE id = ? AND user_id = ?", (story_id, g.user_id)).fetchone()
    if row is None:
        raise not_found("Story")
    story = dict(row)
    story["themes"] = [r[0] for r in db.execute(
        "SELECT theme FROM story_themes WHERE story_id = ? ORDER BY theme", (story_id,))]
    return story


def _stories_with_themes() -> list[dict]:
    # Two queries total (stories, then all their themes) instead of one query per story.
    db = get_db()
    stories = [dict(r) for r in db.execute(
        "SELECT * FROM stories WHERE user_id = ? ORDER BY id DESC", (g.user_id,))]
    by_id = {s["id"]: {**s, "themes": []} for s in stories}
    for story_id, theme in db.execute(
        """SELECT st.story_id, st.theme FROM story_themes st
           JOIN stories s ON s.id = st.story_id WHERE s.user_id = ? ORDER BY st.theme""",
        (g.user_id,),
    ):
        by_id[story_id]["themes"].append(theme)
    return [by_id[s["id"]] for s in stories]


def _theme_counts() -> dict[str, int]:
    return dict(get_db().execute(
        """SELECT st.theme, COUNT(*) FROM story_themes st
           JOIN stories s ON s.id = st.story_id WHERE s.user_id = ? GROUP BY st.theme""",
        (g.user_id,),
    ).fetchall())


@bp.get("/themes")
def list_themes():
    """Common behavioral themes, each with typical interview questions."""
    return jsonify(items=[{"theme": t, "questions": list(qs)} for t, qs in THEMES.items()])


@bp.post("/stories")
@login_required
def create_story():
    data = validate(json_body(), STORY_FIELDS)
    themes = _check_themes(data.pop("themes"))
    db = get_db()
    with db:
        cur = db.execute(
            "INSERT INTO stories (user_id, title, situation, task, action, result) VALUES (?, ?, ?, ?, ?, ?)",
            (g.user_id, data["title"], data["situation"], data["task"], data["action"], data["result"]),
        )
        db.executemany("INSERT INTO story_themes (story_id, theme) VALUES (?, ?)",
                       [(cur.lastrowid, t) for t in themes])
    return jsonify(_load_story(cur.lastrowid)), 201


@bp.get("/stories")
@login_required
def list_stories():
    stories = _stories_with_themes()
    if theme := request.args.get("theme"):
        stories = [s for s in stories if theme in s["themes"]]
    return jsonify(items=stories)


@bp.get("/stories/<int:story_id>")
@login_required
def get_story(story_id: int):
    return jsonify(_load_story(story_id))


@bp.patch("/stories/<int:story_id>")
@login_required
def update_story(story_id: int):
    _load_story(story_id)
    data = validate(json_body(), STORY_FIELDS, partial=True)
    themes = _check_themes(data.pop("themes")) if "themes" in data else None
    db = get_db()
    with db:
        if data:
            assignments = ", ".join(f"{column} = ?" for column in data)
            db.execute(f"UPDATE stories SET {assignments} WHERE id = ?", [*data.values(), story_id])
        if themes is not None:
            db.execute("DELETE FROM story_themes WHERE story_id = ?", (story_id,))
            db.executemany("INSERT INTO story_themes (story_id, theme) VALUES (?, ?)",
                           [(story_id, t) for t in themes])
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
    """How many stories cover each theme, and which themes have none yet."""
    counts = _theme_counts()
    items = [{"theme": t, "stories": counts.get(t, 0)} for t in THEMES]
    missing = [i["theme"] for i in items if i["stories"] == 0]
    return jsonify(items=items, missing=missing, covered=len(THEMES) - len(missing), total=len(THEMES))


@bp.get("/stories/practice")
@login_required
def practice():
    """Pick a practice question.

    With ?theme=..., the question comes from that theme. Otherwise it comes from the theme
    with the fewest stories (ties broken at random), so practice goes where you're least prepared.
    Returns your stories for that theme, to rehearse or to notice you still need one.
    """
    theme = request.args.get("theme")
    if theme is not None and theme not in THEMES:
        raise ApiError(400, "validation_error", f"Unknown theme: {theme}")
    if theme is None:
        counts = _theme_counts()
        fewest = min(counts.get(t, 0) for t in THEMES)
        theme = random.choice([t for t in THEMES if counts.get(t, 0) == fewest])
    stories = [s for s in _stories_with_themes() if theme in s["themes"]]
    return jsonify(theme=theme, question=random.choice(THEMES[theme]), your_stories=stories)
