"""Login state (Flask-Login) and the guard that keeps private routes behind a login.

Every endpoint is private unless it is listed in ``PUBLIC_ENDPOINTS``: the
card, set and search pages stay public and free (C11). A private route answers
an anonymous HTML request with a redirect to the login page, and an anonymous
JSON request with 401.

In ``AUTH_MODE=local-single-user`` every request is signed in as the built-in
local user (``LOCAL_USERNAME``); there is no login page. Config refuses that
mode on a non-loopback host.
"""

from typing import Any

from flask import Flask, current_app, redirect, request, url_for
from flask.typing import ResponseReturnValue
from flask_login import AnonymousUserMixin, LoginManager, UserMixin, current_user

from magic_collector import db
from magic_collector.config import Settings
from magic_collector.models import User
from magic_collector.repositories import users
from magic_collector.services import accounts
from magic_collector.web.errors import error_response
from magic_collector.web.security import wants_json

login_manager = LoginManager()

# Reachable without a login. Anything not listed here needs one (a test checks every route).
PUBLIC_ENDPOINTS = frozenset(
    {
        "static",
        "site.favicon",
        "site.service_worker",
        "site.offline",
        "catalog.view_sets",
        "catalog.view_cards_by_set",
        "catalog.view_card_detail",
        "catalog.api_card_names",
        "catalog.api_card_by_name",
        "settings.set_currency",  # an anonymous visitor's choice lives in a cookie only
        "search.search_cards",
        "search.card_search_api",
        "accounts.login",
        "accounts.signup",
        "view_theme_demo",  # design reference, registered only in debug mode
    }
)

# Private pages an anonymous visitor is sent somewhere public for instead of the login page.
ANONYMOUS_REDIRECTS = {"catalog.index": "catalog.view_sets"}


class AccountUser(UserMixin):
    """The signed-in account as Flask-Login sees it (a detached copy of the row)."""

    def __init__(self, user: User) -> None:
        """Copy what the pages need from the row, so no session is kept open."""
        self.id = user.id
        self.username = user.username
        self.is_admin = user.is_admin
        self.has_password = bool(user.password_hash)

    def get_id(self) -> str:
        """The id Flask-Login keeps in the session."""
        return str(self.id)


class Anonymous(AnonymousUserMixin):
    """A visitor who is not signed in."""

    id = None
    username = ""
    is_admin = False
    has_password = False


def _settings() -> Settings:
    settings: Settings = current_app.config["SETTINGS"]
    return settings


@login_manager.user_loader
def _load_user(user_id: str) -> AccountUser | None:
    if _settings().single_user:
        return None  # the request loader below decides
    try:
        user = users.get(db.get_session(), int(user_id))
    except ValueError:
        return None
    return AccountUser(user) if user else None


@login_manager.request_loader
def _load_local_user(_request: Any) -> AccountUser | None:
    settings = _settings()
    if not settings.single_user:
        return None
    return AccountUser(accounts.local_user(db.get_session(), settings.local_username))


def is_public(endpoint: str | None) -> bool:
    """True when the endpoint may be used without a login."""
    return endpoint is not None and endpoint in PUBLIC_ENDPOINTS


def _guard() -> ResponseReturnValue | None:
    endpoint = request.endpoint
    if endpoint is None or is_public(endpoint) or current_user.is_authenticated:
        return None  # None: unknown URLs fall through to the 404 handler
    if endpoint in ANONYMOUS_REDIRECTS and request.method == "GET":
        return redirect(url_for(ANONYMOUS_REDIRECTS[endpoint]))
    if wants_json():
        return error_response(401, "Log in to use this.")
    target = request.full_path if request.method == "GET" else None
    return redirect(url_for("accounts.login", next=target.rstrip("?") if target else None))


def viewer_id() -> int | None:
    """The signed-in user's id, or None for an anonymous visitor (public pages)."""
    owner = current_user.id
    return int(owner) if owner is not None else None


def current_owner_id() -> int:
    """The signed-in user's id. Only call it from a login-protected route."""
    owner = current_user.id
    if owner is None:
        raise RuntimeError("current_owner_id() called without a signed-in user")
    return int(owner)


def init_app(app: Flask) -> None:
    """Attach Flask-Login and the login guard."""
    login_manager.anonymous_user = Anonymous
    login_manager.session_protection = "basic"
    login_manager.login_view = "accounts.login"
    login_manager.init_app(app)
    app.before_request(_guard)

    @app.context_processor
    def _auth_context() -> dict[str, Any]:
        return {
            "single_user_mode": _settings().single_user,
            "signup_allowed": _settings().allow_signup and not _settings().single_user,
        }
