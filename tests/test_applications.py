def create(client, auth, company, **extra):
    response = client.post("/api/v1/applications", headers=auth,
                           json={"company": company, "role": "SDE Intern", **extra})
    assert response.status_code == 201, response.json
    return response.json


def move(client, auth, app_id, stage):
    response = client.patch(f"/api/v1/applications/{app_id}", headers=auth, json={"stage": stage})
    assert response.status_code == 200, response.json
    return response.json


def test_defaults_to_applied_today(client, auth, clock):
    app = create(client, auth, "Amazon")
    assert app["stage"] == "applied" and app["applied_on"] == clock.day.isoformat()


def test_pipeline_counts_stages_reached_even_after_rejection(client, auth):
    amazon = create(client, auth, "Amazon")
    move(client, auth, amazon["id"], "online_assessment")
    move(client, auth, amazon["id"], "interview")

    google = create(client, auth, "Google")
    move(client, auth, google["id"], "online_assessment")
    move(client, auth, google["id"], "rejected")

    create(client, auth, "Meta")

    pipeline = client.get("/api/v1/applications/pipeline", headers=auth).json
    assert pipeline["total"] == 3
    assert pipeline["reached"] == {"applied": 3, "online_assessment": 2, "interview": 1, "offer": 0}
    assert pipeline["conversion"]["applied_to_online_assessment"] == round(2 / 3, 3)
    assert pipeline["conversion"]["online_assessment_to_interview"] == 0.5
    assert pipeline["current_by_stage"]["rejected"] == 1


def test_application_validation_and_filters(client, auth):
    assert client.post("/api/v1/applications", headers=auth,
                       json={"company": "X", "role": "Y", "stage": "ghosted"}).status_code == 400
    assert client.post("/api/v1/applications", headers=auth,
                       json={"company": "X", "role": "Y", "applied_on": "next week"}).status_code == 400
    a = create(client, auth, "Amazon")
    create(client, auth, "Stripe")
    move(client, auth, a["id"], "interview")
    interviewing = client.get("/api/v1/applications?stage=interview", headers=auth).json["items"]
    assert [i["company"] for i in interviewing] == ["Amazon"]
    assert client.delete(f"/api/v1/applications/{a['id']}", headers=auth).status_code == 204
    assert client.get("/api/v1/applications/pipeline", headers=auth).json["total"] == 1


def test_empty_pipeline_has_no_conversion(client, auth):
    pipeline = client.get("/api/v1/applications/pipeline", headers=auth).json
    assert pipeline["total"] == 0 and all(v is None for v in pipeline["conversion"].values())
