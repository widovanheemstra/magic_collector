"""Site-wide pieces: the favicon, navigation data for every page and the Scryfall 429 answer."""

from typing import Any

from flask import Blueprint, current_app, jsonify, render_template, request
from flask.typing import ResponseReturnValue

from magic_collector import db
from magic_collector.integrations.scryfall import ScryfallRateLimited
from magic_collector.schemas.responses import MessageResponse
from magic_collector.services import collection

bp = Blueprint("site", __name__)

# Top-level destination for each route, used to highlight the sidebar and tab bar.
NAV_ACTIVE_BY_ENDPOINT = {
    "catalog.index": "home",
    "collection.view_collection": "collection",
    "collection.view_collection_group": "collection",
    "decks.view_decks": "decks",
    "decks.deck_view": "deck_builder",
    "decks.deck_edit": "deck_builder",
    "decks.deck_new": "deck_builder",
    "catalog.view_sets": "sets",
    "catalog.view_cards_by_set": "sets",
    "search.search_cards": "search",
    "settings.view_settings": "settings",
}


@bp.route("/favicon.ico")
def favicon() -> ResponseReturnValue:
    """Serve the favicon for browsers that request it at the site root."""
    return current_app.send_static_file("favicon.ico")


@bp.app_context_processor
def inject_navigation() -> dict[str, Any]:
    """Navigation data for the shell: binders with counts, totals and the active destination."""
    context = collection.sidebar_context(db.get_session())
    context["nav_active"] = NAV_ACTIVE_BY_ENDPOINT.get(request.endpoint or "", "")
    return context


@bp.app_errorhandler(ScryfallRateLimited)
def handle_scryfall_rate_limited(error: ScryfallRateLimited) -> ResponseReturnValue:
    """Answer a route that hit Scryfall's rate limit like every other failure."""
    return jsonify(MessageResponse(success=False, message=str(error)).model_dump())


def view_theme_demo() -> ResponseReturnValue:
    """Design reference page (registered only in debug mode)."""
    return render_template("theme_demo.html")
