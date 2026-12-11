from preptrack.behavioral import THEMES

STORY = {
    "title": "Fixed a classroom display before lecture",
    "situation": "A professor's display failed minutes before a lecture.",
    "task": "Get the room working before class started.",
    "action": "Traced the fault to the input switcher and set up a loaner laptop.",
    "result": "Class started on time; I wrote a checklist so the team could fix it faster next time.",
    "themes": ["Helping users", "Problem solving"],
}


def test_themes_list_is_public_and_has_questions(client):
    items = client.get("/api/v1/themes").json["items"]
    assert len(items) == len(THEMES) >= 10
    assert all(i["questions"] for i in items)
    assert "Failure" in [i["theme"] for i in items]


def test_create_and_list_story(client, auth):
    created = client.post("/api/v1/stories", headers=auth, json=STORY)
    assert created.status_code == 201
    assert created.json["themes"] == ["Helping users", "Problem solving"]
    listed = client.get("/api/v1/stories", headers=auth).json["items"]
    assert len(listed) == 1 and listed[0]["themes"] == created.json["themes"]
    assert client.get("/api/v1/stories?theme=Conflict", headers=auth).json["items"] == []


def test_story_validation(client, auth):
    assert client.post("/api/v1/stories", headers=auth, json={**STORY, "themes": []}).status_code == 400
    assert client.post("/api/v1/stories", headers=auth, json={**STORY, "themes": ["Be Nice"]}).status_code == 400
    assert client.post("/api/v1/stories", headers=auth, json={**STORY, "result": ""}).status_code == 400


def test_coverage_shows_missing_themes(client, auth):
    client.post("/api/v1/stories", headers=auth, json=STORY)
    coverage = client.get("/api/v1/stories/coverage", headers=auth).json
    assert coverage["covered"] == 2 and coverage["total"] == len(THEMES)
    assert "Failure" in coverage["missing"] and "Problem solving" not in coverage["missing"]


def test_update_themes_and_delete(client, auth):
    story_id = client.post("/api/v1/stories", headers=auth, json=STORY).json["id"]
    updated = client.patch(f"/api/v1/stories/{story_id}", headers=auth, json={"themes": ["Ownership"]})
    assert updated.json["themes"] == ["Ownership"]
    assert client.delete(f"/api/v1/stories/{story_id}", headers=auth).status_code == 204
    assert client.get("/api/v1/stories/coverage", headers=auth).json["covered"] == 0


def test_practice_for_a_chosen_theme_returns_its_question_and_stories(client, auth):
    client.post("/api/v1/stories", headers=auth, json=STORY)
    result = client.get("/api/v1/stories/practice?theme=Problem solving", headers=auth).json
    assert result["theme"] == "Problem solving"
    assert result["question"] in THEMES["Problem solving"]
    assert [s["title"] for s in result["your_stories"]] == [STORY["title"]]
    assert client.get("/api/v1/stories/practice?theme=Nope", headers=auth).status_code == 400


def test_practice_targets_least_covered_themes(client, auth):
    # Cover every theme except Failure: practice must always pick Failure.
    client.post("/api/v1/stories", headers=auth, json={**STORY, "themes": [t for t in THEMES if t != "Failure"]})
    for _ in range(10):
        result = client.get("/api/v1/stories/practice", headers=auth).json
        assert result["theme"] == "Failure" and result["your_stories"] == []
