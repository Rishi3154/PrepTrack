from test_problems import attempt


def test_patterns_are_ranked_weakest_first(client, auth, make_problem):
    dp = make_problem(title="Coin Change", pattern="dp", difficulty="medium")
    arrays = make_problem(title="Two Sum", pattern="arrays")
    make_problem(title="Untouched", pattern="graphs")
    attempt(client, auth, dp["id"], quality=1, minutes=45, solved=False)
    attempt(client, auth, dp["id"], quality=3, minutes=30, solved=True)
    attempt(client, auth, arrays["id"], quality=5, minutes=5, solved=True)

    items = client.get("/api/v1/analytics/patterns", headers=auth).json["items"]
    assert [i["pattern"] for i in items] == ["dp", "arrays", "graphs"]
    dp_stats = items[0]
    assert dp_stats["attempts"] == 2 and dp_stats["solve_rate"] == 0.5 and dp_stats["avg_minutes"] == 37.5
    assert items[2]["weakness"] is None


def test_summary_counts_and_streak(client, auth, make_problem, clock):
    a = make_problem(title="A")
    make_problem(title="B")
    for _ in range(3):  # practice three days in a row
        attempt(client, auth, a["id"], quality=5)
        clock.advance(1)

    summary = client.get("/api/v1/analytics/summary", headers=auth).json
    # Nothing logged yet "today", so the streak still counts through yesterday.
    assert summary["streak_days"] == 3
    assert summary["problems"] == 2
    assert summary["mastered"] == 1  # A has 3 successful repetitions
    assert summary["attempts_last_7_days"] == 3

    clock.advance(1)  # a missed day breaks the streak
    assert client.get("/api/v1/analytics/summary", headers=auth).json["streak_days"] == 0


def test_empty_account_summary(client, auth):
    summary = client.get("/api/v1/analytics/summary", headers=auth).json
    assert summary == {"problems": 0, "due_today": 0, "mastered": 0, "attempts_last_7_days": 0, "streak_days": 0}
