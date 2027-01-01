"""Decks surface: the deck list, the deck builder and every change to a deck."""

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue
from pydantic import ValidationError

from magic_collector import db
from magic_collector.schemas.requests import (
    AddDeckRequest,
    DeckCardChange,
    DeckCommanderChange,
    DeckCoverRequest,
    DeckIdRequest,
    DeckRename,
    DraftDeckRequest,
    DraftViewRequest,
    SearchQuery,
    UpdateDeckForm,
)
from magic_collector.schemas.responses import (
    DeckClearedResponse,
    DeckCommanderResponse,
    DeckCoverResponse,
    DeckRenamedResponse,
    MessageResponse,
)
from magic_collector.services import deck_pages, decks, search
from magic_collector.services.errors import ServiceError
from magic_collector.services.tile_images import TileImageRefused
from magic_collector.web import limits
from magic_collector.web.auth import current_owner_id
from magic_collector.web.context import current_currency
from magic_collector.web.uploads import (
    PreparedImage,
    UploadRejected,
    discard,
    prepared_upload,
    store,
)
from magic_collector.web.validation import (
    json_body,
    json_errors,
    json_tile_refused,
    service_failure,
)

bp = Blueprint("decks", __name__)


@bp.route("/decks")
def view_decks() -> ResponseReturnValue:
    """All decks with ownership stats."""
    return render_template(
        "decks.html",
        decks=deck_pages.deck_list(db.get_session(), current_currency(), owner=current_owner_id()),
    )


@bp.route("/add_deck", methods=["POST"])
def add_deck() -> ResponseReturnValue:
    """Add a new deck from a JSON body."""
    try:
        body = AddDeckRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    with db.unit_of_work() as session:
        decks.create_from_json(session, body, owner=current_owner_id())
    return MessageResponse(success=True, message="Deck added successfully").model_dump()


@bp.route("/delete_deck", methods=["POST"])
def delete_deck() -> ResponseReturnValue:
    """Delete a deck."""
    try:
        body = DeckIdRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            released = decks.delete(session, body.deck_id, owner=current_owner_id())
    except ServiceError as error:
        return service_failure(error)
    discard(released)
    return MessageResponse(success=True, message="Deck deleted successfully").model_dump()


@bp.route("/delete_all_decks", methods=["POST"])
def delete_all_decks() -> ResponseReturnValue:
    """Delete every deck."""
    with db.unit_of_work() as session:
        count, released = decks.delete_all(session, owner=current_owner_id())
    discard(released)
    return MessageResponse(
        success=True, message=f"Successfully deleted {count} decks from the database"
    ).model_dump()


@bp.route("/deck/<int:deck_id>/clear", methods=["POST"])
def clear_deck(deck_id: int) -> ResponseReturnValue:
    """Remove every card from a deck without deleting the deck."""
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            decks.clear(session, deck_id, owner=owner)
    except ServiceError as error:
        return service_failure(error)
    view = deck_pages.builder_view(db.get_session(), deck_id, current_currency(), owner=owner)
    return DeckClearedResponse(view=view).model_dump()


@bp.route("/deck/<int:deck_id>/cover", methods=["POST"])
def deck_cover(deck_id: int) -> ResponseReturnValue:
    """Use the art of a card in the deck as its cover (the builder's ★ row button)."""
    try:
        body = DeckCoverRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            released = decks.set_cover_card(session, deck_id, body.name, owner=owner)
    except ServiceError as error:
        return service_failure(error)
    discard(released)
    view = deck_pages.builder_view(db.get_session(), deck_id, current_currency(), owner=owner)
    return DeckCoverResponse(view=view).model_dump()


@bp.route("/deck/<int:deck_id>/commander", methods=["POST"])
def deck_commander(deck_id: int) -> ResponseReturnValue:
    """Mark or unmark a main-deck card as a commander (the builder's shield row button)."""
    try:
        body = DeckCommanderChange.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            decks.set_commander(session, deck_id, body.name, body.commander, owner=owner)
    except ServiceError as error:
        return service_failure(error)
    view = deck_pages.builder_view(db.get_session(), deck_id, current_currency(), owner=owner)
    return DeckCommanderResponse(view=view).model_dump()


@bp.route("/api/deck/<int:deck_id>/warnings")
@limits.public_api
def deck_warnings_api(deck_id: int) -> ResponseReturnValue:
    """Preview playability warnings for a format without saving the deck."""
    try:
        result = deck_pages.warnings_preview(
            db.get_session(),
            deck_id,
            current_currency(),
            request.args.get("format"),
            owner=current_owner_id(),
        )
    except deck_pages.DeckNotFound:
        return jsonify({"warnings": [], "error": "Deck not found"}), 404
    return result.model_dump(exclude_none=True)


@bp.route("/deck/<int:deck_id>")
def deck_view(deck_id: int) -> ResponseReturnValue:
    """The deck builder (a Svelte component, ADR 0009) for a saved deck."""
    missing = [name for name in request.args.get("missing", "").split("|") if name]
    try:
        context = deck_pages.builder_page(
            db.get_session(),
            deck_id,
            current_currency(),
            request.args.get("group", "type"),
            missing,
            owner=current_owner_id(),
        )
    except deck_pages.DeckNotFound:
        return "Deck not found", 404
    return render_template("deck_builder.html", **context)


@bp.route("/deck/<int:deck_id>/edit")
def deck_edit(deck_id: int) -> ResponseReturnValue:
    """Editing happens inline on the builder page."""
    return redirect(url_for("decks.deck_view", deck_id=deck_id))


@bp.route("/deck/new")
def deck_new() -> ResponseReturnValue:
    """Open an unsaved deck in the builder (not stored until saved)."""
    context = deck_pages.new_builder_page(
        db.get_session(), current_currency(), owner=current_owner_id()
    )
    return render_template("deck_builder.html", **context)


@bp.route("/deck/<int:deck_id>/cards", methods=["POST"])
def deck_cards(deck_id: int) -> ResponseReturnValue:
    """Add, update, remove or move a card row of a deck, by name."""
    try:
        change = DeckCardChange.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            result = decks.set_card(
                session, deck_id, change, current_currency(), owner=current_owner_id()
            )
    except ServiceError as error:
        return service_failure(error)
    return result.model_dump()


@bp.route("/deck/<int:deck_id>/add_to_collection", methods=["POST"])
def add_deck_to_collection(deck_id: int) -> ResponseReturnValue:
    """Make the pool hold the deck's cards, in a "Deck: <name>" binder."""
    try:
        with db.unit_of_work() as session:
            result = decks.add_to_collection(session, deck_id, owner=current_owner_id())
    except ServiceError as error:
        return service_failure(error)
    return result.model_dump()


@bp.route("/api/deck/save_draft", methods=["POST"])
def save_deck_draft() -> ResponseReturnValue:
    """Persist the unsaved template deck and its card list."""
    try:
        body = DraftDeckRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            result = decks.save_draft(session, body, current_currency(), owner=current_owner_id())
    except TileImageRefused as error:
        return json_tile_refused(error)
    return result.model_dump()


@bp.route("/api/deck/draft_view", methods=["POST"])
@limits.public_api
def deck_draft_view() -> ResponseReturnValue:
    """The new builder's view of an unsaved deck after one change or paste (ADR 0009).

    Stores nothing.
    """
    try:
        body = DraftViewRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    try:
        result = deck_pages.draft_view(
            db.get_session(), body, current_currency(), owner=current_owner_id()
        )
    except ServiceError as error:
        return service_failure(error)
    return result.model_dump()


@bp.route("/api/deck/<int:deck_id>/rename", methods=["POST"])
def deck_rename_api(deck_id: int) -> ResponseReturnValue:
    """Rename a deck (the click-to-edit title on the deck builder)."""
    try:
        body = DeckRename.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            decks.rename(session, deck_id, body.name, owner=current_owner_id())
    except ServiceError as error:
        return service_failure(error)
    return DeckRenamedResponse(name=body.name).model_dump()


@bp.route("/api/deck_advanced_search")
@limits.public_api
def deck_advanced_search_api() -> ResponseReturnValue:
    """Advanced card search results for the deck builder's search panel."""
    try:
        query = SearchQuery.from_args(request.args, strict=True)
    except ValidationError as exc:
        return json_errors(exc)
    return search.deck_search(
        db.get_session(), query, current_currency(), owner=current_owner_id()
    ).model_dump()


@bp.route("/update_deck", methods=["POST"])
def update_deck() -> ResponseReturnValue:
    """Create or update a deck from the editor form (header only, or with card lists)."""
    try:
        form = UpdateDeckForm.model_validate({key: request.form.get(key) for key in request.form})
    except ValidationError as exc:
        return json_errors(exc)
    try:
        image = prepared_upload()
    except UploadRejected as exc:
        return service_failure(ServiceError(f"Image not saved: {exc}"))
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            result, released = decks.save_form(session, form, owner=owner)
    except TileImageRefused as error:
        return json_tile_refused(error)
    except ServiceError as error:
        return service_failure(error)
    discard(released)
    if image and result.deck_id is not None:
        # The image was checked before the save and is written only after the
        # deck is committed, so a failed save never leaves an orphan file.
        _store_deck_upload(result.deck_id, image, owner=owner)
    if result.deck_id is not None:
        # The builder shows the saved deck at once (owner decision, ticket 07).
        view = deck_pages.builder_view(
            db.get_session(), result.deck_id, current_currency(), owner=owner
        )
        result = result.model_copy(update={"view": view})
    return result.model_dump()


def _store_deck_upload(deck_id: int, image: PreparedImage, *, owner: int) -> None:
    """Write a checked upload for a committed deck, then drop the cover it replaced."""
    saved_url = store("decks", deck_id, image)
    with db.unit_of_work() as session:
        released = decks.set_uploaded_cover(session, deck_id, saved_url, owner=owner)
    discard(released)
