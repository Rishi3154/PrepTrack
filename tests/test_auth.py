import sqlite3

from conftest import register


def test_register_and_me(client, auth):
    response = client.get("/api/v1/auth/me", headers=auth)
    assert response.status_code == 200
    assert response.json["email"] == "rishi@example.com"


def test_email_is_case_insensitive_and_unique(client, auth):
    response = client.post("/api/v1/auth/register", json={"email": "RISHI@example.com", "password": "another-pass"})
    assert response.status_code == 409
    assert response.json["error"]["code"] == "email_taken"


def test_register_validates_input(client):
    bad_email = client.post("/api/v1/auth/register", json={"email": "nope", "password": "long-enough"})
    short_pw = client.post("/api/v1/auth/register", json={"email": "a@b.co", "password": "short"})
    not_json = client.post("/api/v1/auth/register", data="hello", content_type="text/plain")
    assert bad_email.status_code == short_pw.status_code == not_json.status_code == 400
    assert not_json.json["error"]["code"] == "invalid_json"


def test_login_success_and_failure(client, auth):
    ok = client.post("/api/v1/auth/login", json={"email": "rishi@example.com", "password": "correct-horse"})
    wrong = client.post("/api/v1/auth/login", json={"email": "rishi@example.com", "password": "wrong-horse"})
    unknown = client.post("/api/v1/auth/login", json={"email": "who@example.com", "password": "correct-horse"})
    assert ok.status_code == 200 and "token" in ok.json
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json == unknown.json  # no hint about which emails exist


def test_protected_routes_need_a_valid_token(client):
    assert client.get("/api/v1/problems").status_code == 401
    assert client.get("/api/v1/problems", headers={"Authorization": "Bearer made-up"}).status_code == 401
    assert client.get("/api/v1/problems", headers={"Authorization": "Basic abc"}).status_code == 401


def test_logout_revokes_token(client, auth):
    assert client.post("/api/v1/auth/logout", headers=auth).status_code == 204
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 401


def test_expired_token_is_rejected(client, auth, app):
    with sqlite3.connect(app.config["DATABASE"]) as conn:
        conn.execute("UPDATE tokens SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 401


def test_login_is_rate_limited(client):
    register(client)
    body = {"email": "rishi@example.com", "password": "wrong-horse"}
    statuses = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(4)]
    assert statuses == [401, 401, 401, 429]
    blocked = client.post("/api/v1/auth/login", json=body)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_stored_tokens_are_hashed(client, auth, app):
    raw = auth["Authorization"].split()[1]
    with sqlite3.connect(app.config["DATABASE"]) as conn:
        stored = [r[0] for r in conn.execute("SELECT token_hash FROM tokens")]
    assert raw not in stored and len(stored[0]) == 64
