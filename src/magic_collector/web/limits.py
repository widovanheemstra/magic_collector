"""Rate limits (Flask-Limiter) on the routes that call Scryfall and on the public JSON API.

Scryfall-backed routes are limited so this app never makes a user's clicks
turn into a flood of Scryfall calls (C3). The public JSON endpoints are
limited so they cannot serve as an open card-data API (C13). Login and
sign-up posts are limited against password guessing. Limits are
per client address and stored in memory locally (``RATE_LIMIT_STORAGE``).
Values come from the settings at request time.
"""

from flask import Flask, current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from magic_collector.config import Settings

limiter = Limiter(key_func=get_remote_address, default_limits=[], headers_enabled=True)


def _settings() -> Settings:
    settings: Settings = current_app.config["SETTINGS"]
    return settings


# Decorators for the routes. A route with both gets both.
scryfall = limiter.limit(lambda: _settings().rate_limit_scryfall, scope="scryfall")
public_api = limiter.limit(lambda: _settings().rate_limit_api, scope="api")
# Login and sign-up posts, against password guessing (only POSTs count).
login = limiter.limit(lambda: _settings().rate_limit_login, scope="login", methods=["POST"])


def init_app(app: Flask, settings: Settings) -> None:
    """Attach the limiter to the app with the configured storage."""
    app.config["RATELIMIT_STORAGE_URI"] = settings.rate_limit_storage
    app.config["RATELIMIT_ENABLED"] = settings.rate_limit_enabled
    limiter.init_app(app)
