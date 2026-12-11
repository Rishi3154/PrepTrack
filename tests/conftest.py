from datetime import date, timedelta

import pytest

from preptrack import create_app


class FakeClock:
    def __init__(self, start: date):
        self.day = start

    def advance(self, days: int) -> None:
        self.day += timedelta(days=days)


@pytest.fixture
def clock():
    return FakeClock(date(2027, 1, 1))


@pytest.fixture
def app(tmp_path, clock):
    return create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.db"),
        "TODAY": lambda: clock.day,
        "LOGIN_RATE_LIMIT": (3, 60.0),
    })


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, email="rishi@example.com", password="correct-horse"):
    response = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.json
    return {"Authorization": f"Bearer {response.json['token']}"}


@pytest.fixture
def auth(client):
    return register(client)


@pytest.fixture
def make_problem(client, auth):
    def _make(title="Two Sum", pattern="hash map", difficulty="easy", headers=None):
        response = client.post("/api/v1/problems", headers=headers or auth,
                               json={"title": title, "pattern": pattern, "difficulty": difficulty})
        assert response.status_code == 201, response.json
        return response.json
    return _make
