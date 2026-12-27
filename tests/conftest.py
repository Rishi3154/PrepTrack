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


try:
    import libsql  # noqa: F401
    BACKENDS = ["sqlite", "libsql"]
except ImportError:  # pragma: no cover
    BACKENDS = ["sqlite"]


@pytest.fixture(params=BACKENDS)
def app(request, tmp_path, clock):
    # Every API test runs twice: against stdlib sqlite3 and against the libsql client used on Vercel.
    db_file = str(tmp_path / "test.db")
    return create_app({
        "TESTING": True,
        "DATABASE": db_file,
        "TURSO_DATABASE_URL": db_file if request.param == "libsql" else None,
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
