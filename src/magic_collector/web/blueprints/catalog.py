"""Catalog surface: home, sets, a set's cards, card detail, Scryfall fetch and lookups."""

import logging

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue
from markupsafe import escape
from pydantic import ValidationError

from magic_collector import db
from magic_collector.integrations.scryfall import ScryfallError, ScryfallRateLimited
from magic_collector.schemas.requests import CardByNameQuery, CardNameQuery, SetCodeChoice
from magic_collector.schemas.responses import (
    AddedResponse,
    CardByNameResponse,
    MessageResponse,
    NamesResponse,
)
from magic_collector.services import catalog, catalog_sync
from magic_collector.web import limits
from magic_collector.web.auth import current_owner_id, viewer_id
from magic_collector.web.context import current_currency
from magic_collector.web.validation import json_errors

logger = logging.getLogger(__name__)

bp = Blueprint("catalog", __name__)

RATE_LIMITED_MESSAGE = "Scryfall is rate limiting us (HTTP 429). Wait a few minutes and try again."


@bp.route("/")
def index() -> ResponseReturnValue:
    """Home overview: collection stats, binders, recent additions and recent sets."""
    return render_template(
        "index.html",
        **catalog.home_overview(db.get_session(), current_currency(), owner=current_owner_id()),
    )


@bp.route("/sets")
def view_sets() -> ResponseReturnValue:
    """View all sets with owned/synced stats."""
    return render_template(
        "sets.html", **catalog.sets_overview(db.get_session(), owner=viewer_id())
    )


@bp.route("/cards/<set_code>")
def view_cards_by_set(set_code: str) -> ResponseReturnValue:
    """View cards for a specific set, with per-card ownership and sorting."""
    context = catalog.set_cards(
        db.get_session(),
        set_code,
        current_currency(),
        request.args.get("sort", "collector"),
        owned_only=bool(request.args.get("owned")),
        owner=viewer_id(),
    )
    if context is None:
        return redirect(url_for("catalog.view_sets"))
    return render_template("cards.html", **context)


def _back_link(set_code: str | None) -> tuple[str | None, str | None]:
    """Where "back" leads, from the ``from`` query parameter set by the originating page."""
    origin = request.args.get("from")
    if origin == "collection" and request.args.get("group_id"):
        return url_for("collection.view_collection_group", group_id=request.args["group_id"]), (
            "Back to Collection"
        )
    if origin == "owned":
        return url_for("collection.view_owned_cards"), "Back to Collection"
    if origin == "deck" and request.args.get("deck_id"):
        return url_for("decks.deck_view", deck_id=request.args["deck_id"]), "Back to Deck"
    if origin == "set" and request.args.get("set_code"):
        return url_for("catalog.view_cards_by_set", set_code=request.args["set_code"]), (
            "Back to Set"
        )
    if set_code:
        return url_for("catalog.view_cards_by_set", set_code=set_code), "Back to Set"
    return None, None


@bp.route("/card/<card_id>")
def view_card_detail(card_id: str) -> ResponseReturnValue:
    """View detailed information for a specific card."""
    detail = catalog.card_detail(db.get_session(), card_id, current_currency(), owner=viewer_id())
    if detail is None:
        return render_template("card_detail.html", card=None)
    back_url, back_label = _back_link(detail.set_info.code if detail.set_info else None)
    return render_template(
        "card_detail.html",
        card=detail.card,
        set_info=detail.set_info,
        non_foil_qty=detail.non_foil_qty,
        foil_qty=detail.foil_qty,
        card_faces_data=detail.card_faces_data,
        other_printings=detail.other_printings,
        groups_owned=detail.groups_owned,
        add_groups=detail.add_groups,
        binder_picks=detail.binder_picks,
        decks_used=detail.decks_used,
        legal_formats=detail.legal_formats,
        non_legal_formats=detail.non_legal_formats,
        prices_strip=detail.prices_strip,
        scryfall_uri=detail.scryfall_uri,
        back_url=back_url,
        back_label=back_label,
    )


@bp.route("/fetch_sets", methods=["POST"])
@limits.scryfall
def fetch_sets() -> ResponseReturnValue:
    """Fetch and store sets from Scryfall."""
    try:
        count = catalog_sync.sync_sets()
    except ScryfallRateLimited:
        return MessageResponse(success=False, message=RATE_LIMITED_MESSAGE).model_dump(), 429
    except ScryfallError as exc:
        logger.warning("Error fetching sets: %s", exc)
        return MessageResponse(success=False, message="Failed to fetch sets").model_dump()
    return MessageResponse(success=True, message=f"Fetched and stored {count} sets").model_dump()


@bp.route("/fetch_cards/<set_code>", methods=["POST"])
@limits.scryfall
def fetch_cards(set_code: str) -> ResponseReturnValue:
    """Fetch and store the cards of one set from Scryfall."""
    try:
        choice = SetCodeChoice.model_validate({"set_code": set_code})
    except ValidationError as exc:
        return json_errors(exc)
    try:
        count = catalog_sync.sync_set_cards(choice.set_code)
    except ScryfallRateLimited:
        return MessageResponse(success=False, message=RATE_LIMITED_MESSAGE).model_dump(), 429
    except ScryfallError as exc:
        logger.warning("Error fetching cards for set %s: %s", choice.set_code, exc)
        count = 0
    if count:
        return MessageResponse(
            success=True, message=f"Fetched and stored {count} cards for set {choice.set_code}"
        ).model_dump()
    return MessageResponse(
        success=False, message=f"Failed to fetch cards for set {choice.set_code}"
    ).model_dump()


@bp.route("/refresh_card/<card_id>", methods=["POST"])
@limits.scryfall
def refresh_card(card_id: str) -> ResponseReturnValue:
    """Refresh one card from Scryfall (prices younger than 24 h are kept)."""
    # ScryfallRateLimited (429) and other ScryfallErrors (502) are answered by web/errors.py.
    prices_kept = catalog_sync.refresh_card(card_id)
    if prices_kept is None:
        return "Card not found in Scryfall API", 404
    note = (
        " Its prices were skipped: we refresh prices at most once per 24 hours."
        if prices_kept
        else ""
    )
    link = url_for("catalog.view_card_detail", card_id=card_id)
    return f"Card {escape(card_id)} refreshed successfully.{note} <a href='{escape(link)}'>View card</a>"


@bp.route("/add_set_to_collection/<set_code>", methods=["POST"])
@limits.scryfall
def add_set_to_collection(set_code: str) -> ResponseReturnValue:
    """Add 1x of every card in a set to the pool (fetching the set's cards when needed)."""
    try:
        choice = SetCodeChoice.model_validate({"set_code": set_code})
    except ValidationError as exc:
        return json_errors(exc)
    with db.unit_of_work() as session:
        result = catalog.add_set_to_collection(session, choice.set_code, owner=current_owner_id())
    if not result.success:
        return MessageResponse(success=False, message=result.message).model_dump()
    return AddedResponse(
        added=result.added, already_present=result.already_present, message=result.message
    ).model_dump()


@bp.route("/api/card_names")
@limits.public_api
def api_card_names() -> ResponseReturnValue:
    """Up to 8 distinct card names starting with the query (for autocomplete)."""
    try:
        query = CardNameQuery.model_validate({"q": request.args.get("q")})
    except ValidationError as exc:
        return json_errors(exc)
    return NamesResponse(names=catalog.card_names(db.get_session(), query.q)).model_dump()


@bp.route("/api/card_by_name")
@limits.public_api
def api_card_by_name() -> ResponseReturnValue:
    """Card detail JSON for the best stored printing of a name (used by the deck view)."""
    try:
        query = CardByNameQuery.model_validate({"name": request.args.get("name")})
    except ValidationError as exc:
        return json_errors(exc)
    card = catalog.card_by_name(db.get_session(), query.name)
    if card is None:
        return jsonify(
            MessageResponse(
                success=False, message=f'Card "{query.name}" is not in the local database'
            ).model_dump()
        ), 404
    return CardByNameResponse(card=card).model_dump()
