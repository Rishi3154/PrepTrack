from conftest import register


def attempt(client, auth, problem_id, quality=4, minutes=15, solved=True):
    response = client.post(f"/api/v1/problems/{problem_id}/attempts", headers=auth,
                           json={"quality": quality, "minutes": minutes, "solved": solved})
    assert response.status_code == 201, response.json
    return response.json


def due_titles(client, auth):
    return [p["title"] for p in client.get("/api/v1/reviews/today", headers=auth).json["items"]]


def test_new_problem_is_due_today_with_normalized_pattern(client, auth, make_problem, clock):
    p = make_problem(pattern="  Sliding   WINDOW ")
    assert p["pattern"] == "sliding window"
    assert p["due_on"] == clock.day.isoformat()
    assert due_titles(client, auth) == ["Two Sum"]


def test_problem_validation(client, auth):
    cases = [
        {"title": "", "pattern": "dp", "difficulty": "easy"},
        {"title": "X", "pattern": "dp", "difficulty": "impossible"},
        {"title": "X", "pattern": "dp"},
        {"title": "X", "pattern": "dp", "difficulty": "easy", "url": "ftp://x"},
        {"title": "X", "pattern": "dp", "difficulty": "easy", "extra": 1},
        {"title": 123, "pattern": "dp", "difficulty": "easy"},
    ]
    for body in cases:
        response = client.post("/api/v1/problems", headers=auth, json=body)
        assert response.status_code == 400, body
        assert response.json["error"]["code"] == "validation_error"


def test_duplicate_title_conflicts(client, auth, make_problem):
    make_problem()
    response = client.post("/api/v1/problems", headers=auth,
                           json={"title": "Two Sum", "pattern": "x", "difficulty": "easy"})
    assert response.status_code == 409


def test_users_cannot_see_each_others_problems(client, auth, make_problem):
    p = make_problem()
    other = register(client, email="someone@example.com")
    assert client.get(f"/api/v1/problems/{p['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/v1/problems/{p['id']}", headers=other).status_code == 404
    assert client.get("/api/v1/problems", headers=other).json["total"] == 0


def test_list_filters_and_pagination(client, auth, make_problem):
    for i in range(5):
        make_problem(title=f"DP {i}", pattern="dp", difficulty="medium")
    make_problem(title="Graph 1", pattern="graphs", difficulty="hard")
    page = client.get("/api/v1/problems?pattern=dp&limit=2&offset=2", headers=auth).json
    assert page["total"] == 5 and len(page["items"]) == 2
    hard = client.get("/api/v1/problems?difficulty=hard", headers=auth).json
    assert [p["title"] for p in hard["items"]] == ["Graph 1"]
    assert client.get("/api/v1/problems?limit=0", headers=auth).status_code == 400
    assert client.get("/api/v1/problems?difficulty=x", headers=auth).status_code == 400


def test_update_and_delete(client, auth, make_problem):
    p = make_problem()
    updated = client.patch(f"/api/v1/problems/{p['id']}", headers=auth, json={"difficulty": "medium"})
    assert updated.status_code == 200 and updated.json["difficulty"] == "medium"
    assert client.patch(f"/api/v1/problems/{p['id']}", headers=auth, json={}).status_code == 400
    assert client.delete(f"/api/v1/problems/{p['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/v1/problems/{p['id']}", headers=auth).status_code == 404


def test_review_schedule_follows_sm2_over_time(client, auth, make_problem, clock):
    p = make_problem()

    attempt(client, auth, p["id"], quality=4)          # day 0 -> due in 1 day
    assert due_titles(client, auth) == []
    clock.advance(1)
    assert due_titles(client, auth) == ["Two Sum"]

    result = attempt(client, auth, p["id"], quality=4)  # -> due in 6 days
    assert result["problem"]["interval_days"] == 6
    clock.advance(5)
    assert due_titles(client, auth) == []
    clock.advance(1)
    assert due_titles(client, auth) == ["Two Sum"]

    detail = client.get(f"/api/v1/problems/{p['id']}", headers=auth).json
    assert len(detail["attempts"]) == 2 and detail["attempts"][0]["solved"] is True


def test_unsolved_attempt_counts_as_failure(client, auth, make_problem):
    p = make_problem()
    attempt(client, auth, p["id"], quality=5)
    attempt(client, auth, p["id"], quality=5)
    result = attempt(client, auth, p["id"], quality=5, solved=False)
    assert result["quality"] == 2
    assert result["problem"]["repetitions"] == 0 and result["problem"]["interval_days"] == 1


def test_attempt_validation(client, auth, make_problem):
    p = make_problem()
    for body in ({"quality": 6, "minutes": 5, "solved": True},
                 {"quality": 3, "minutes": -1, "solved": True},
                 {"quality": 3, "minutes": 5, "solved": "yes"},
                 {"quality": True, "minutes": 5, "solved": True}):
        assert client.post(f"/api/v1/problems/{p['id']}/attempts", headers=auth, json=body).status_code == 400
    assert client.post("/api/v1/problems/999/attempts", headers=auth,
                       json={"quality": 3, "minutes": 5, "solved": True}).status_code == 404


def test_reviews_are_ordered_most_overdue_first(client, auth, make_problem, clock):
    old = make_problem(title="Old")
    clock.advance(3)
    make_problem(title="New")
    items = client.get("/api/v1/reviews/today", headers=auth).json["items"]
    assert [i["title"] for i in items] == ["Old", "New"]
    assert items[0]["days_overdue"] == 3 and old["id"] == items[0]["id"]
