"""Decode JSON text stored in database columns."""

import json
from typing import Any


def parse_json_or_none(json_str: Any) -> Any:
    """Parse a JSON column into a Python object, or None when empty or invalid.

    A value that is already decoded (a dict or list, as the ORM returns it) is
    returned unchanged.
    """
    if not json_str:
        return None
    if isinstance(json_str, dict | list):
        return json_str
    try:
        return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        return None
