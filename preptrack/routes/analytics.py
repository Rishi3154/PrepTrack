from datetime import date, timedelta

from flask import Blueprint, g, jsonify

from ..auth import login_required
from ..clock import today
from ..db import get_db

bp = Blueprint("analytics", __name__, url_prefix="/api/v1/analytics")


@bp.get("/patterns")
@login_required
def patterns():
    """Per-pattern stats, weakest first.

    weakness score = (1 - solve rate) * 0.6 + (1 - avg quality / 5) * 0.4
    Patterns with no attempts yet are listed last.
    """
    rows = get_db().execute(
        """SELECT p.pattern,
                  COUNT(DISTINCT p.id)         AS problems,
                  COUNT(a.id)                  AS attempts,
                  AVG(a.solved)                AS solve_rate,
                  AVG(a.quality)               AS avg_quality,
                  AVG(a.minutes)               AS avg_minutes
           FROM problems p LEFT JOIN attempts a ON a.problem_id = p.id
           WHERE p.user_id = ?
           GROUP BY p.pattern""",
        (g.user_id,),
    ).fetchall()

    items = []
    for r in rows:
        item = {"pattern": r["pattern"], "problems": r["problems"], "attempts": r["attempts"]}
        if r["attempts"]:
            item["solve_rate"] = round(r["solve_rate"], 3)
            item["avg_quality"] = round(r["avg_quality"], 2)
            item["avg_minutes"] = round(r["avg_minutes"], 1)
            item["weakness"] = round((1 - r["solve_rate"]) * 0.6 + (1 - r["avg_quality"] / 5) * 0.4, 3)
        else:
            item.update(solve_rate=None, avg_quality=None, avg_minutes=None, weakness=None)
        items.append(item)

    items.sort(key=lambda i: (i["weakness"] is None, -(i["weakness"] or 0), i["pattern"]))
    return jsonify(items=items)


def _streak(days: set[date], end: date) -> int:
    """Consecutive days with at least one attempt, ending today (or yesterday, if nothing yet today)."""
    if end not in days:
        end -= timedelta(days=1)
    streak = 0
    while end in days:
        streak += 1
        end -= timedelta(days=1)
    return streak


@bp.get("/summary")
@login_required
def summary():
    db = get_db()
    t = today()
    totals = db.execute(
        """SELECT COUNT(*) AS problems,
                  SUM(due_on <= ?) AS due_today,
                  SUM(repetitions >= 3) AS mastered
           FROM problems WHERE user_id = ?""",
        (t.isoformat(), g.user_id),
    ).fetchone()
    attempt_days = db.execute(
        """SELECT DISTINCT a.attempted_on FROM attempts a JOIN problems p ON p.id = a.problem_id
           WHERE p.user_id = ?""",
        (g.user_id,),
    ).fetchall()
    week_ago = (t - timedelta(days=6)).isoformat()
    last7 = db.execute(
        """SELECT COUNT(*) FROM attempts a JOIN problems p ON p.id = a.problem_id
           WHERE p.user_id = ? AND a.attempted_on >= ?""",
        (g.user_id, week_ago),
    ).fetchone()[0]
    days = {date.fromisoformat(r[0]) for r in attempt_days}
    return jsonify(
        problems=totals["problems"],
        due_today=totals["due_today"] or 0,
        mastered=totals["mastered"] or 0,
        attempts_last_7_days=last7,
        streak_days=_streak(days, t),
    )
