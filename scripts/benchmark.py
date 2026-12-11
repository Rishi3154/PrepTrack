"""Measure endpoint latency on a seeded database.

Seeds one user with N problems and M attempts directly in SQLite, then calls the
read-heavy endpoints through Flask's test client (no network) and prints p50/p95.

    python scripts/benchmark.py --problems 2000 --attempts 20000
"""

import argparse
import random
import sqlite3
import statistics
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preptrack import create_app  # noqa: E402

PATTERNS = ["arrays", "hash map", "two pointers", "sliding window", "binary search", "linked list", "trees",
            "graphs", "heap", "backtracking", "dynamic programming", "greedy", "intervals", "tries", "bit manipulation"]


def seed(db_path: str, problems: int, attempts: int, today: date) -> None:
    rng = random.Random(42)
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO users (id, email, password_hash) VALUES (1, 'bench@example.com', 'x')")
        conn.executemany(
            "INSERT INTO problems (user_id, title, pattern, difficulty, ease, interval_days, repetitions, due_on) "
            "VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
            [(f"Problem {i}", rng.choice(PATTERNS), rng.choice(["easy", "medium", "hard"]),
              round(rng.uniform(1.3, 2.8), 2), rng.randint(0, 60), rng.randint(0, 6),
              (today + timedelta(days=rng.randint(-30, 60))).isoformat()) for i in range(problems)],
        )
        conn.executemany(
            "INSERT INTO attempts (problem_id, attempted_on, quality, minutes, solved) VALUES (?, ?, ?, ?, ?)",
            [(rng.randint(1, problems), (today - timedelta(days=rng.randint(0, 90))).isoformat(),
              rng.randint(0, 5), rng.randint(3, 60), rng.randint(0, 1)) for _ in range(attempts)],
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--problems", type=int, default=2000)
    parser.add_argument("--attempts", type=int, default=20000)
    parser.add_argument("--requests", type=int, default=300)
    args = parser.parse_args()

    today = date(2027, 1, 15)
    db_path = str(Path(tempfile.mkdtemp()) / "bench.db")
    app = create_app({"DATABASE": db_path, "TODAY": lambda: today})
    seed(db_path, args.problems, args.attempts, today)

    client = app.test_client()
    token = client.post("/api/v1/auth/register", json={"email": "u@example.com", "password": "bench-password"}).json
    # Move the seeded data onto the registered user.
    with sqlite3.connect(db_path) as conn:
        uid = conn.execute("SELECT id FROM users WHERE email = 'u@example.com'").fetchone()[0]
        conn.execute("UPDATE problems SET user_id = ?", (uid,))
    headers = {"Authorization": f"Bearer {token['token']}"}

    print(f"{args.problems:,} problems, {args.attempts:,} attempts, {args.requests} requests per endpoint")
    for path in ["/api/v1/reviews/today", "/api/v1/analytics/patterns", "/api/v1/analytics/summary",
                 "/api/v1/problems?pattern=graphs&limit=50"]:
        timings = []
        for _ in range(args.requests):
            start = time.perf_counter()
            response = client.get(path, headers=headers)
            timings.append((time.perf_counter() - start) * 1000)
            assert response.status_code == 200
        timings.sort()
        p95 = timings[int(len(timings) * 0.95) - 1]
        print(f"  {path:45s} p50 {statistics.median(timings):6.2f} ms   p95 {p95:6.2f} ms")


if __name__ == "__main__":
    main()
