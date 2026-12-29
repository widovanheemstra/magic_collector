"""Settings surface: display currency and theme, the settings page, database stats."""

import logging

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue
from pydantic import ValidationError
from werkzeug.wrappers import Response

from magic_collector import db
from magic_collector.schemas.requests import CurrencyChoice, ThemeChoice, field_errors
from magic_collector.schemas.responses import DatabaseStatsResponse, MessageResponse
from magic_collector.services import database_stats, preferences

logger = logging.getLogger(__name__)

bp = Blueprint("settings", __name__)


def current_currency() -> str:
    """Display currency for the current request (used by other surfaces until they move)."""
    return preferences.get_currency(db.get_session(), cookie=request.cookies.get("currency"))


@bp.app_context_processor
def inject_settings() -> dict[str, str]:
    """Template variables every page needs: currency, its symbol and the theme."""
    session = db.get_session()
    currency = current_currency()
    return {
        "currency": currency,
        "currency_symbol": preferences.CURRENCY_SYMBOLS[currency],
        "theme": preferences.get_theme(session),
    }


def _back() -> Response:
    return redirect(request.referrer or url_for("catalog.index"))


def _flash_invalid(exc: ValidationError) -> None:
    for error in field_errors(exc):
        flash(f"Invalid {error.field}: {error.message}", "error")


@bp.route("/set_currency/<currency>")
def set_currency(currency: str) -> ResponseReturnValue:
    """Persist the display currency and return to the referring page."""
    try:
        choice = CurrencyChoice.model_validate({"currency": currency})
    except ValidationError as exc:
        _flash_invalid(exc)
        return _back()
    preferences.save_currency(db.get_session(), choice.currency)
    resp = _back()
    # The cookie is kept for compatibility with older pages.
    resp.set_cookie("currency", choice.currency, max_age=60 * 60 * 24 * 365)
    return resp


@bp.route("/set_theme/<theme>")
def set_theme(theme: str) -> ResponseReturnValue:
    """Persist the display theme and return to the referring page."""
    try:
        choice = ThemeChoice.model_validate({"theme": theme})
    except ValidationError as exc:
        _flash_invalid(exc)
        return _back()
    preferences.save_theme(db.get_session(), choice.theme)
    return _back()


@bp.route("/settings")
def view_settings() -> ResponseReturnValue:
    """Settings page: appearance, currency and data management."""
    session = db.get_session()
    return render_template(
        "settings.html",
        stats=database_stats.get_database_stats(session),
        current_theme=preferences.get_theme(session),
        current_currency=current_currency(),
    )


@bp.route("/get_database_stats")
def get_database_stats() -> ResponseReturnValue:
    """Database statistics as JSON."""
    try:
        stats = database_stats.get_database_stats(db.get_session())
    except Exception as exc:
        logger.exception("Could not read database stats")
        return MessageResponse(
            success=False, message=f"Error getting database stats: {exc}"
        ).model_dump()
    return DatabaseStatsResponse(stats=stats).model_dump()
