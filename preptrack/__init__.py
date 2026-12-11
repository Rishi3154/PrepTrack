"""PrepTrack: an interview-prep tracker API (spaced repetition, weak spots, behavioral stories, applications)."""

import os
from datetime import date

from flask import Flask, jsonify, send_from_directory

from .db import init_db
from .errors import register_error_handlers
from .ratelimit import SlidingWindowLimiter

__version__ = "1.0.0"


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config.update(
        DATABASE=os.environ.get("PREPTRACK_DB", "instance/preptrack.db"),
        TODAY=date.today,
        LOGIN_RATE_LIMIT=(10, 60.0),  # 10 attempts per IP per minute
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if config:
        app.config.update(config)
    app.json.sort_keys = False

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
