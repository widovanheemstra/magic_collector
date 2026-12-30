"""Selection-mode surface: batch actions on cards picked on a set, search or binder page."""

from collections.abc import Callable
from typing import Any

from flask import Blueprint, Response
from flask.typing import ResponseReturnValue
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from magic_collector import db
from magic_collector.schemas.requests import (
    BinderSelectionRequest,
    DeckSelectionRequest,
    ExportSelectionRequest,
    SelectionRequest,
)
from magic_collector.services import selection
from magic_collector.services.errors import ServiceError
from magic_collector.web import limits
from magic_collector.web.auth import current_owner_id
from magic_collector.web.validation import json_errors, parse_json, service_failure

bp = Blueprint("selection", __name__)


def _run_write[Body: SelectionRequest](
    model: type[Body], action: Callable[[Session, Body], BaseModel]
) -> ResponseReturnValue:
    """Parse the body, run ``action`` in one unit of work and answer with its result."""
    try:
        body = parse_json(model)
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            result = action(session, body)
    except ServiceError as error:
        return service_failure(error)
    return result.model_dump(exclude_none=True)


@bp.route("/api/selection/options")
@limits.public_api
def selection_options() -> ResponseReturnValue:
    """Existing binders and decks for the reusable selection-mode pickers."""
    return selection.options(db.get_session(), owner=current_owner_id()).model_dump()


@bp.route("/api/selection/collection/preview", methods=["POST"])
def selection_collection_preview() -> ResponseReturnValue:
    """Before/after My Collection quantities for the batch add confirmation."""
    return _run_write(
        SelectionRequest,
        lambda session, body: selection.preview_add(
            session, body.card_ids, owner=current_owner_id()
        ),
    )


@bp.route("/api/selection/collection/add", methods=["POST"])
def selection_collection_add() -> ResponseReturnValue:
    """Add 1 non-foil copy of each selected card to My Collection (the pool)."""
    return _run_write(
        SelectionRequest,
        lambda session, body: selection.add_to_collection(
            session, body.card_ids, owner=current_owner_id()
        ),
    )


@bp.route("/api/selection/collection/remove_one", methods=["POST"])
def selection_collection_remove_one() -> ResponseReturnValue:
    """Take one copy (non-foil first, else foil) of each selected card out of My Collection."""
    return _run_write(
        SelectionRequest,
        lambda session, body: selection.remove_one_from_collection(
            session, body.card_ids, owner=current_owner_id()
        ),
    )


@bp.route("/api/selection/collection/delete", methods=["POST"])
def selection_collection_delete() -> ResponseReturnValue:
    """Completely remove selected owned cards from My Collection and binders."""
    return _run_write(
        SelectionRequest,
        lambda session, body: selection.delete_from_collection(
            session, body.card_ids, owner=current_owner_id()
        ),
    )


@bp.route("/api/selection/binder", methods=["POST"])
def selection_add_to_binder() -> ResponseReturnValue:
    """Add the selection to an existing binder or create a new binder with it."""
    return _run_write(
        BinderSelectionRequest,
        lambda session, body: selection.add_to_binder(
            session,
            body.card_ids,
            new_name=body.new_name,
            binder_id=body.binder_id,
            owner=current_owner_id(),
        ),
    )


@bp.route("/api/selection/deck", methods=["POST"])
def selection_add_to_deck() -> ResponseReturnValue:
    """Add the selection to an existing deck or create a new deck prefilled with it."""
    return _run_write(
        DeckSelectionRequest,
        lambda session, body: selection.add_to_deck(
            session,
            body.card_ids,
            new_name=body.new_name,
            deck_id=body.deck_id,
            owner=current_owner_id(),
        ),
    )


@bp.route("/api/selection/export", methods=["POST"])
def selection_export() -> ResponseReturnValue:
    """Download the selection as an Arena-format text file (1 copy per card)."""
    try:
        body = parse_json(ExportSelectionRequest)
    except ValidationError as exc:
        return json_errors(exc)
    try:
        text = selection.export_lines(db.get_session(), body.card_ids)
    except ServiceError as error:
        return service_failure(error)
    filename = f"{body.set_code}-selection.txt" if body.set_code else "selection.txt"
    headers: dict[str, Any] = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(text, mimetype="text/plain", headers=headers)
