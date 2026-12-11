"""Small request-body validator, so every endpoint rejects bad input the same way."""

from collections.abc import Callable
from datetime import date
from typing import Any

from flask import request

from .errors import ApiError


class Field:
    def __init__(
        self,
        kind: type | tuple,
        required: bool = True,
        choices: tuple | None = None,
        min_value: int | None = None,
        max_value: int | None = None,
        max_length: int = 5000,
        check: Callable[[Any], bool] | None = None,
        check_message: str = "is invalid",
    ):
        self.kind = kind
        self.required = required
        self.choices = choices
        self.min_value = min_value
        self.max_value = max_value
        self.max_length = max_length
        self.check = check
        self.check_message = check_message


def json_body() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_json", "Request body must be a JSON object")
    return body


def validate(body: dict, spec: dict[str, Field], partial: bool = False) -> dict:
    """Check ``body`` against ``spec`` and return only the known fields.

    With ``partial=True`` (for PATCH), missing fields are allowed but at least one must be present.
    """
    unknown = set(body) - set(spec)
    if unknown:
        raise ApiError(400, "validation_error", f"Unknown field(s): {', '.join(sorted(unknown))}")

    clean = {}
    for name, field in spec.items():
        if name not in body or body[name] is None:
            if field.required and not partial:
                raise ApiError(400, "validation_error", f"'{name}' is required")
            continue
        value = body[name]
        # bool is a subclass of int in Python, so reject it explicitly for int fields.
        if field.kind is int and isinstance(value, bool):
            raise ApiError(400, "validation_error", f"'{name}' must be an integer")
        if not isinstance(value, field.kind):
            kind = field.kind.__name__ if isinstance(field.kind, type) else "valid type"
            raise ApiError(400, "validation_error", f"'{name}' must be of type {kind}")
        if isinstance(value, str):
            value = value.strip()
            if field.required and not value:
                raise ApiError(400, "validation_error", f"'{name}' must not be empty")
            if len(value) > field.max_length:
                raise ApiError(400, "validation_error", f"'{name}' is longer than {field.max_length} characters")
        if field.choices is not None and value not in field.choices:
            raise ApiError(400, "validation_error", f"'{name}' must be one of: {', '.join(map(str, field.choices))}")
        if field.min_value is not None and value < field.min_value:
            raise ApiError(400, "validation_error", f"'{name}' must be at least {field.min_value}")
        if field.max_value is not None and value > field.max_value:
            raise ApiError(400, "validation_error", f"'{name}' must be at most {field.max_value}")
        if field.check is not None and not field.check(value):
            raise ApiError(400, "validation_error", f"'{name}' {field.check_message}")
        clean[name] = value

    if partial and not clean:
        raise ApiError(400, "validation_error", "No fields to update")
    return clean


def is_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def is_http_url(value: str) -> bool:
    return value.startswith(("http://", "https://"))


def pagination() -> tuple[int, int]:
    try:
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        raise ApiError(400, "validation_error", "'limit' and 'offset' must be integers") from None
    if not 1 <= limit <= 200 or offset < 0:
        raise ApiError(400, "validation_error", "'limit' must be 1-200 and 'offset' must be 0 or more")
    return limit, offset
