"""Search surface: the advanced search page and the card picker API."""

from flask import Blueprint, render_template, request
from flask.typing import ResponseReturnValue
from pydantic import ValidationError

from magic_collector import db
from magic_collector.schemas.requests import CardPickerQuery, SearchQuery
from magic_collector.services import search
from magic_collector.web import limits
from magic_collector.web.auth import viewer_id
from magic_collector.web.context import current_currency
from magic_collector.web.validation import json_errors

bp = Blueprint("search", __name__)


@bp.route("/search")
def search_cards() -> ResponseReturnValue:
    """Advanced search: free text, structured fields and filters over the cards table."""
    context = search.search_page(
        db.get_session(), SearchQuery.from_args(request.args), current_currency(), owner=viewer_id()
    )
    return render_template("search.html", **context)


@bp.route("/api/card_search")
@limits.public_api
def card_search_api() -> ResponseReturnValue:
    """Cards for the deck-builder add panel and the tile card picker.

    ``scope`` is ``owned_first`` (default), ``owned_only`` or ``all``.
    """
    try:
        query = CardPickerQuery.model_validate(
            {"q": request.args.get("q"), "scope": request.args.get("scope")}
        )
    except ValidationError as exc:
        return json_errors(exc)
    return search.card_picker(
        db.get_session(), query, current_currency(), owner=viewer_id()
    ).model_dump()
