from datetime import date

from flask import current_app


def today() -> date:
    """Today's date. Tests replace app.config["TODAY"] to control time."""
    return current_app.config["TODAY"]()
