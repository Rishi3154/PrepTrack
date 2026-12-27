"""PrepTrack: an interview-prep tracker API (spaced repetition, weak spots, behavioral stories, applications)."""

import os
from datetime import date

from flask import Flask, jsonify, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

from .db import init_db
from .errors import register_error_handlers
from .ratelimit import SlidingWindowLimiter

__version__ = "1.0.0"


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config.update(
        DATABASE=os.environ.get("PREPTRACK_DB", "instance/preptrack.db"),
        # Hosted libSQL database (Turso). When set, it is used instead of the local SQLite file.
        TURSO_DATABASE_URL=os.environ.get("TURSO_DATABASE_URL"),
        TURSO_AUTH_TOKEN=os.environ.get("TURSO_AUTH_TOKEN"),
        TODAY=date.today,
        LOGIN_RATE_LIMIT=(10, 60.0),  # 10 attempts per IP per minute
        MAX_CONTENT_LENGTH=64 * 1024,
        # Number of reverse proxies in front of the app (e.g. 1 on Fly.io). When set, the client IP
        # comes from X-Forwarded-For, so the login rate limit is per visitor, not per proxy.
        TRUSTED_PROXIES=int(os.environ.get("PREPTRACK_TRUSTED_PROXIES", "0")),
    )
    if config:
        app.config.update(config)
    app.json.sort_keys = False
    if app.config["TRUSTED_PROXIES"]:
        n = app.config["TRUSTED_PROXIES"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)

    init_db(app)
    register_error_handlers(app)
    app.extensions["login_limiter"] = SlidingWindowLimiter(*app.config["LOGIN_RATE_LIMIT"])

    from . import auth
    from .routes import analytics, applications, problems, stories

    for module in (auth, problems, analytics, stories, applications):
        app.register_blueprint(module.bp)

    @app.get("/healthz")
    def health():
        return jsonify(status="ok", version=__version__)

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    return app
