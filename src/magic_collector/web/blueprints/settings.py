"""Settings surface: display currency and theme, the settings page, database stats."""

import logging

from flask import Blueprint, current_app, redirect, render_template, url_for
from flask.typing import ResponseReturnValue
from pydantic import ValidationError
from werkzeug.wrappers import Response

from magic_collector import db
from magic_collector.schemas.requests import CurrencyChoice, ThemeChoice
from magic_collector.schemas.responses import DatabaseStatsResponse
from magic_collector.services import database_stats, preferences
from magic_collector.web import limits
from magic_collector.web.auth import current_owner_id, viewer_id
from magic_collector.web.context import current_currency
from magic_collector.web.security import safe_referrer
from magic_collector.web.validation import flash_invalid

logger = logging.getLogger(__name__)

bp = Blueprint("settings", __name__)


@bp.app_context_processor
def inject_settings() -> dict[str, str]:
    """Template variables every page needs: currency, its symbol and the theme."""
    session = db.get_session()
    currency = current_currency()
    return {
        "currency": currency,
        "currency_symbol": preferences.CURRENCY_SYMBOLS[currency],
        "theme": preferences.get_theme(session, owner=viewer_id()),
    }


def _back() -> Response:
    return redirect(safe_referrer(url_for("catalog.index")))


@bp.route("/set_currency/<currency>", methods=["POST"])
def set_currency(currency: str) -> ResponseReturnValue:
    """Store the display currency and return to the referring page.

    Public: a signed-in user's choice is saved in their settings; an anonymous
    visitor's lives only in the cookie.
    """
    try:
        choice = CurrencyChoice.model_validate({"currency": currency})
    except ValidationError as exc:
        flash_invalid(exc)
        return _back()
    owner = viewer_id()
    if owner is not None:
        preferences.save_currency(db.get_session(), choice.currency, owner=owner)
    resp = _back()
    # The cookie carries the choice for anonymous visitors (and older pages).
    resp.set_cookie(
        "currency",
        choice.currency,
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        samesite="Lax",
        secure=current_app.config["SESSION_COOKIE_SECURE"],
    )
    return resp


@bp.route("/set_theme/<theme>", methods=["POST"])
def set_theme(theme: str) -> ResponseReturnValue:
    """Persist the display theme and return to the referring page."""
    try:
        choice = ThemeChoice.model_validate({"theme": theme})
    except ValidationError as exc:
        flash_invalid(exc)
        return _back()
    preferences.save_theme(db.get_session(), choice.theme, owner=current_owner_id())
    return _back()


@bp.route("/settings")
def view_settings() -> ResponseReturnValue:
    """Settings page: appearance, currency and data management."""
    session = db.get_session()
    return render_template(
        "settings.html",
        stats=database_stats.get_database_stats(session, owner=current_owner_id()),
        current_theme=preferences.get_theme(session, owner=current_owner_id()),
        current_currency=current_currency(),
    )


@bp.route("/get_database_stats")
@limits.public_api
def get_database_stats() -> ResponseReturnValue:
    """Database statistics as JSON."""
    stats = database_stats.get_database_stats(db.get_session(), owner=current_owner_id())
    return DatabaseStatsResponse(stats=stats).model_dump()
