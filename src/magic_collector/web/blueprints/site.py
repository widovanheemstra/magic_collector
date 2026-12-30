"""Site-wide pieces: the favicon and navigation data for every page (errors: web/errors.py)."""

from pathlib import Path
from typing import Any

from flask import Blueprint, current_app, make_response, render_template, request
from flask.typing import ResponseReturnValue

from magic_collector import db
from magic_collector.services import collection
from magic_collector.web.auth import viewer_id
from magic_collector.web.headers import THEME_DEMO_CSP

bp = Blueprint("site", __name__)

# Top-level destination for each route, used to highlight the sidebar and tab bar.
NAV_ACTIVE_BY_ENDPOINT = {
    "catalog.index": "home",
    "collection.view_collection": "collection",
    "collection.view_collection_group": "collection",
    "collection.view_owned_cards": "collection",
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


@bp.route("/sw.js")
def service_worker() -> ResponseReturnValue:
    """The service worker, served from the site root so its scope is the whole app.

    The app version goes into its cache name, so a release replaces the cached shell.
    """
    from importlib import metadata

    try:
        version = metadata.version("magic-collector")
    except metadata.PackageNotFoundError:
        version = "dev"
    source = (Path(current_app.static_folder or "") / "js" / "sw.js").read_text(encoding="utf-8")
    response = make_response(source.replace("__VERSION__", version))
    response.mimetype = "text/javascript"
    response.headers["Cache-Control"] = "no-cache"
    return response


@bp.route("/offline")
def offline() -> ResponseReturnValue:
    """The page the service worker shows without a network. It holds no personal data."""
    return render_template("offline.html")


@bp.app_context_processor
def inject_navigation() -> dict[str, Any]:
    """Navigation data for the shell: binders with counts, totals and the active destination."""
    context = collection.sidebar_context(db.get_session(), owner=viewer_id())
    context["nav_active"] = NAV_ACTIVE_BY_ENDPOINT.get(request.endpoint or "", "")
    return context


def view_theme_demo() -> ResponseReturnValue:
    """Design reference page (registered only in debug mode), with its own looser CSP."""
    response = make_response(render_template("theme_demo.html"))
    response.headers["Content-Security-Policy"] = THEME_DEMO_CSP
    return response
