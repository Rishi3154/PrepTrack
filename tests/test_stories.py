STORY = {
    "title": "Fixed the lecture hall projector before class",
    "situation": "A professor's display failed five minutes before a 200-person lecture.",
    "task": "Get the room working before class started.",
    "action": "Diagnosed the input switcher and swapped in a loaner laptop.",
    "result": "Class started on time; I wrote a checklist for the team.",
    "principles": ["Customer Obsession", "Bias for Action"],
}


def test_principles_list_is_public(client):
    items = client.get("/api/v1/principles").json["items"]
    assert len(items) == 16 and "Ownership" in items


def test_create_and_list_story(client, auth):
    created = client.post("/api/v1/stories", headers=auth, json=STORY)
    assert created.status_code == 201
    assert created.json["principles"] == ["Bias for Action", "Customer Obsession"]
    listed = client.get("/api/v1/stories", headers=auth).json["items"]
    assert len(listed) == 1 and listed[0]["principles"] == created.json["principles"]


def test_story_validation(client, auth):
    assert client.post("/api/v1/stories", headers=auth, json={**STORY, "principles": []}).status_code == 400
    assert client.post("/api/v1/stories", headers=auth, json={**STORY, "principles": ["Be Nice"]}).status_code == 400
    assert client.post("/api/v1/stories", headers=auth, json={**STORY, "result": ""}).status_code == 400


def test_coverage_shows_missing_principles(client, auth):
    client.post("/api/v1/stories", headers=auth, json=STORY)
    coverage = client.get("/api/v1/stories/coverage", headers=auth).json
    assert coverage["covered"] == 2 and coverage["total"] == 16
    assert "Ownership" in coverage["missing"] and "Bias for Action" not in coverage["missing"]


def test_update_principles_and_delete(client, auth):
    story_id = client.post("/api/v1/stories", headers=auth, json=STORY).json["id"]
    updated = client.patch(f"/api/v1/stories/{story_id}", headers=auth, json={"principles": ["Ownership"]})
    assert updated.json["principles"] == ["Ownership"]
    assert client.delete(f"/api/v1/stories/{story_id}", headers=auth).status_code == 204
    assert client.get("/api/v1/stories/coverage", headers=auth).json["covered"] == 0
