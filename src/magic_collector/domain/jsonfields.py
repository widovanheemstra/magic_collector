"""Decode JSON text stored in database columns."""

import json
from typing import Any


def parse_json_or_none(json_str: str | None) -> Any:
    """Parse a JSON column into a Python object, or None when empty or invalid."""
    if not json_str:
        return None
    try:
        return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        return None
