from preptrack import create_app

LOGIN = {"email": "nobody@example.com", "password": "wrong"}


def _app(tmp_path, proxies):
    return create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.db"),
        "LOGIN_RATE_LIMIT": (1, 60.0),
        "TRUSTED_PROXIES": proxies,
    })


def _login(client, ip):
    return client.post("/api/v1/auth/login", json=LOGIN, headers={"X-Forwarded-For": ip})


def test_behind_proxy_rate_limit_is_per_client_ip(tmp_path):
    client = _app(tmp_path, 1).test_client()
    assert _login(client, "1.1.1.1").status_code == 401
    assert _login(client, "2.2.2.2").status_code == 401
    assert _login(client, "1.1.1.1").status_code == 429


def test_without_trusted_proxy_forwarded_header_is_ignored(tmp_path):
    client = _app(tmp_path, 0).test_client()
    assert _login(client, "1.1.1.1").status_code == 401
    assert _login(client, "2.2.2.2").status_code == 429
