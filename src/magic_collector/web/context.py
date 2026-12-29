"""Per-request facts every surface reads (display currency)."""

from flask import request

from magic_collector import db
from magic_collector.services import preferences


def current_currency() -> str:
    """Display currency for the current request: the stored setting, else the cookie."""
    return preferences.get_currency(db.get_session(), cookie=request.cookies.get("currency"))
