"""Collection surface: the pool, binders as views, quantities, price refresh and bulk add."""

from typing import Protocol

from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    stream_with_context,
    url_for,
)
from flask.typing import ResponseReturnValue
from pydantic import ValidationError
from sqlalchemy.orm import Session

from magic_collector import db
from magic_collector.domain import perspectives, sorting
from magic_collector.schemas.requests import (
    AddToCollectionRequest,
    BinderCardRequest,
    BinderForm,
    BulkAddRequest,
    DeleteBindersRequest,
    ResolveCardsRequest,
    SearchQuery,
    UpdateQuantityRequest,
)
from magic_collector.schemas.responses import (
    AddedResponse,
    DeletedResponse,
    MessageResponse,
    QuantityResponse,
)
from magic_collector.services import bulk_add, collection, price_refresh, search
from magic_collector.services.collection import SORT_MODES, VIEW_STYLES, BinderError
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
    flash_invalid,
    flash_tile_refused,
    json_body,
    json_errors,
    service_failure,
)

bp = Blueprint("collection", __name__)

# Binder tiles the /collection overview shows per screen width (two rows of
# 6 / 5 / 4 columns, three tiles on a phone); the CSS hides the rest. Keep in
# step with the .mc-binders-grid.is-overview rules in app.css.
OVERVIEW_SIZES = (12, 10, 8, 3)


# --- Quantities -------------------------------------------------------------------


@bp.route("/add_to_collection", methods=["POST"])
def add_to_collection() -> ResponseReturnValue:
    """Add copies of a printing to the pool (and to a binder when one is given)."""
    try:
        body = AddToCollectionRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            collection.add_to_pool(
                session,
                body.card_id,
                body.quantity,
                body.is_foil,
                group_id=body.group_id,
                owner=owner,
            )
            non_foil, foil = collection.get_quantities(session, body.card_id, owner=owner)
    except BinderError as error:
        return service_failure(error)
    finish = "foil" if body.is_foil else "non-foil"
    return QuantityResponse(
        message=f"Added {body.quantity} {finish} card(s) to collection",
        non_foil_qty=non_foil,
        foil_qty=foil,
    ).model_dump(exclude_none=True)


@bp.route("/update_collection_quantity", methods=["POST"])
def update_collection_quantity() -> ResponseReturnValue:
    """Set the exact pool quantity of a card in one finish (0 removes it)."""
    try:
        body = UpdateQuantityRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            new_quantity = collection.set_quantity(
                session,
                body.card_id,
                body.quantity,
                body.is_foil,
                group_id=body.group_id,
                owner=owner,
            )
            non_foil, foil = collection.get_quantities(session, body.card_id, owner=owner)
    except BinderError as error:
        return service_failure(error)
    finish = "foil" if body.is_foil else "non-foil"
    return QuantityResponse(
        message=f"Updated {finish} quantity to {new_quantity}",
        non_foil_qty=non_foil,
        foil_qty=foil,
        new_quantity=new_quantity,
    ).model_dump(exclude_none=True)


@bp.route("/clear_collection", methods=["POST"])
def clear_collection() -> ResponseReturnValue:
    """Clear every card from the collection and every binder."""
    with db.unit_of_work() as session:
        count = collection.clear(session, owner=current_owner_id())
    return MessageResponse(
        success=True, message=f"Successfully cleared {count} cards from collection"
    ).model_dump()


@bp.route("/update_collection_prices", methods=["POST"])
@limits.scryfall
def update_collection_prices() -> ResponseReturnValue:
    """Refresh prices and legality of the owned cards, streaming progress as NDJSON.

    Cards refreshed less than 24 h ago are skipped and reported as ``skipped``.
    """
    session = db.get_session()
    plan = price_refresh.plan_refresh(session, owner=current_owner_id())
    return Response(
        stream_with_context(price_refresh.refresh_events(session, plan)),
        mimetype="application/x-ndjson",
    )


# --- Collection and binder pages ---------------------------------------------------


@bp.route("/collection")
def view_collection() -> ResponseReturnValue:
    """Collection overview: the stats, the binders and the by-set table.

    The old "All cards" view (``?view=cards``) is now ``/collection/owned``.
    """
    if request.args.get("view") == "cards":
        return redirect(url_for("collection.view_owned_cards"))
    perspective = perspectives.perspective_or_default(request.args.get("by"))
    sort, direction = sorting.parse_breakdown_sort(
        request.args.get("sort"), request.args.get("dir"), perspective
    )
    binders_all = request.args.get("binders") == "all"
    context = collection.overview(
        db.get_session(), current_currency(), perspective, sort, direction, owner=current_owner_id()
    )
    return render_template(
        "collection.html",
        binders_all=binders_all,
        overview_sizes=OVERVIEW_SIZES,
        perspective_labels=perspectives.PERSPECTIVE_LABELS,
        sort_headers=_sort_headers(perspective, sort, direction, binders_all),
        **context,
    )


def _sort_headers(
    perspective: str, sort: str | None, direction: str, binders_all: bool
) -> dict[str, dict[str, str]]:
    """Per sortable column of the "By" table: its state and the link to the next one.

    A header cycles ascending -> descending -> cleared (the default order).
    """
    headers = {}
    for column in sorting.breakdown_columns(perspective):
        next_sort, next_dir = sorting.next_breakdown_sort(column, sort, direction)
        headers[column] = {
            "state": direction if column == sort else "none",
            "href": url_for(
                "collection.view_collection",
                by=None if perspective == "set" else perspective,
                sort=next_sort,
                dir=next_dir,
                binders="all" if binders_all else None,
            ),
        }
    return headers


@bp.route("/collection/owned")
def view_owned_cards() -> ResponseReturnValue:
    """Every card in the pool: the advanced search over owned cards, paginated."""
    context = search.owned_cards_page(
        db.get_session(),
        SearchQuery.from_args(request.args),
        current_currency(),
        owner=current_owner_id(),
    )
    return render_template("collection_owned.html", **context)


@bp.route("/collection/<int:group_id>")
def view_collection_group(group_id: int) -> ResponseReturnValue:
    """All cards of one binder; My Collection is the pool and lives at ``/collection/owned``."""
    if collection.is_my_collection(db.get_session(), group_id, owner=current_owner_id()):
        return redirect(url_for("collection.view_owned_cards"))
    sort_mode = request.args.get("sort", "collector_number")
    if sort_mode not in SORT_MODES:
        sort_mode = "collector_number"
    view_style = request.args.get("view", "grid")
    if view_style not in VIEW_STYLES:
        view_style = "grid"
    context = collection.binder_detail(
        db.get_session(), group_id, current_currency(), sort_mode, owner=current_owner_id()
    )
    if context is None:  # missing, or another user's binder: the same answer
        return _binder_missing()
    return render_template(
        "group_detail.html", sort_mode=sort_mode, view_style=view_style, **context
    )


@bp.route("/collection/<int:group_id>/make_deck", methods=["POST"])
def make_deck_from_group(group_id: int) -> ResponseReturnValue:
    """Create a deck pre-filled with the binder's cards (by name, quantities summed)."""
    with db.unit_of_work() as session:
        result = collection.make_deck_from_binder(session, group_id, owner=current_owner_id())
    if result.outcome == "missing":
        return _binder_missing()
    if result.outcome == "empty":
        return redirect(url_for("collection.view_collection_group", group_id=group_id))
    return redirect(url_for("decks.deck_view", deck_id=result.deck_id))


# --- Binders ---------------------------------------------------------------------------


def _binder_missing() -> ResponseReturnValue:
    """Back to the collection with a message. Another user's binder looks the same as a missing one."""
    flash("That binder does not exist (any more).", "error")
    return redirect(url_for("collection.view_collection"))


def _binder_form() -> BinderForm:
    return BinderForm.model_validate(
        {"name": request.form.get("name"), "image_url": request.form.get("image_url")}
    )


@bp.route("/collection_groups", methods=["POST"])
def create_collection_group() -> ResponseReturnValue:
    """Create a custom binder (name, and a tile image by URL or upload)."""
    try:
        form = _binder_form()
    except ValidationError as exc:
        flash_invalid(exc)
        return redirect(url_for("collection.view_collection"))
    try:
        image = prepared_upload()
    except UploadRejected as exc:
        flash(f"Image not saved: {exc}", "error")
        return redirect(url_for("collection.view_collection"))
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            group_id = collection.create_binder(session, form.name, form.image_url, owner=owner)
    except TileImageRefused as error:
        flash_tile_refused(error)
        return redirect(url_for("collection.view_collection"))
    if image:
        _store_binder_upload(group_id, image, owner=owner)
    return redirect(url_for("collection.view_collection_group", group_id=group_id))


class _BinderAction(Protocol):
    def __call__(self, session: Session, group_id: int, card_id: str, *, owner: int) -> None: ...


def _binder_card(group_id: int, action: _BinderAction, success_message: str) -> ResponseReturnValue:
    """Run a binder membership change for the card id in the JSON body or form."""
    try:
        body = BinderCardRequest.model_validate(
            json_body() or {"card_id": request.form.get("card_id")}
        )
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            action(session, group_id, body.card_id, owner=current_owner_id())
    except BinderError as error:
        return service_failure(error)
    return MessageResponse(success=True, message=success_message).model_dump()


@bp.route("/collection_groups/<int:group_id>/cards/add", methods=["POST"])
def add_card_to_collection_group(group_id: int) -> ResponseReturnValue:
    """Hand-pick an owned pool card into a binder (membership only)."""
    return _binder_card(group_id, collection.pick_card_into_binder, "Added to binder")


@bp.route("/collection_groups/<int:group_id>/cards/remove", methods=["POST"])
def remove_card_from_collection_group(group_id: int) -> ResponseReturnValue:
    """Remove a card from a binder. Membership only; pool ownership is kept."""
    return _binder_card(group_id, collection.unpick_card_from_binder, "Removed from binder")


@bp.route("/collection_groups/<int:group_id>/update", methods=["POST"])
def update_collection_group(group_id: int) -> ResponseReturnValue:
    """Rename a binder or change its image (URL or upload)."""
    back = url_for("collection.view_collection_group", group_id=group_id)
    try:
        form = _binder_form()
    except ValidationError as exc:
        flash_invalid(exc)
        return redirect(back)
    try:
        image = prepared_upload()
    except UploadRejected as exc:
        flash(f"Image not saved: {exc}", "error")
        return redirect(back)
    owner = current_owner_id()
    try:
        with db.unit_of_work() as session:
            released = collection.update_binder(
                session, group_id, form.name, form.image_url, owner=owner
            )
    except BinderError:
        return _binder_missing()
    except TileImageRefused as error:
        flash_tile_refused(error)
        return redirect(back)
    discard(released)
    if image:
        _store_binder_upload(group_id, image, owner=owner)
    return redirect(back)


def _store_binder_upload(group_id: int, image: PreparedImage, *, owner: int) -> None:
    """Write a checked upload for a committed binder, then drop the image it replaced."""
    saved_url = store("binders", group_id, image)
    with db.unit_of_work() as session:
        released = collection.set_uploaded_binder_image(session, group_id, saved_url, owner=owner)
    discard(released)


@bp.route("/collection_groups/<int:group_id>/delete", methods=["POST"])
def delete_collection_group(group_id: int) -> ResponseReturnValue:
    """Delete a binder and its membership. Pool ownership is never changed."""
    try:
        with db.unit_of_work() as session:
            released = collection.delete_binder(session, group_id, owner=current_owner_id())
    except BinderError as error:
        return service_failure(error)
    discard(released)
    return MessageResponse(success=True, message="Group deleted").model_dump()


@bp.route("/collection_groups/delete", methods=["POST"])
def delete_collection_groups() -> ResponseReturnValue:
    """Delete the selected binders in one go. Pool ownership is never changed."""
    try:
        body = DeleteBindersRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    with db.unit_of_work() as session:
        deleted, released = collection.delete_binders(
            session, body.group_ids, owner=current_owner_id()
        )
    discard(released)
    return DeletedResponse(
        deleted=deleted, message=f"Deleted {deleted} binder{'s' if deleted != 1 else ''}"
    ).model_dump()


# --- Bulk add ----------------------------------------------------------------------------


@bp.route("/api/resolve_cards", methods=["POST"])
def resolve_cards() -> ResponseReturnValue:
    """Parse and resolve bulk-add lines into a preview list."""
    try:
        body = ResolveCardsRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    result = bulk_add.resolve_lines(db.get_session(), body.lines, body.force_foil)
    return result.model_dump()


@bp.route("/bulk_add", methods=["POST"])
def bulk_add_cards() -> ResponseReturnValue:
    """Add resolved cards to a binder (additive; merges into existing pool rows)."""
    try:
        body = BulkAddRequest.model_validate(json_body())
    except ValidationError as exc:
        return json_errors(exc)
    try:
        with db.unit_of_work() as session:
            added = bulk_add.bulk_add(
                session, body.group_id, list(body.cards), owner=current_owner_id()
            )
    except BinderError as error:
        return service_failure(error)
    return AddedResponse(
        added=added, message=f"Added {added} card{'s' if added != 1 else ''}"
    ).model_dump()
