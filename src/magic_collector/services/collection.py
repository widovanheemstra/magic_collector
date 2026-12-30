"""The collection: one pool of owned copies, with binders as views over it (ADR 0001).

My Collection is the only place quantities are recorded, split by finish
(foil / non-foil). Binders hold hand-picked membership and never copy or
double-count. Every foil and timestamp rule lives here.

Functions take a ``Session`` and never commit: the caller wraps a multi-step
write in ``db.unit_of_work()`` so it commits (or rolls back) as one. Every
function works on one owner's data (ticket 29, decision D21): reads take
``owner=None`` for an anonymous visitor (who owns nothing), writes need a user.
"""

from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import func
from sqlalchemy.orm import Session

from magic_collector.domain import perspectives
from magic_collector.domain.card_images import card_id_from_image_url
from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.domain.sorting import sort_binder_cards, sort_breakdown_rows
from magic_collector.repositories import collection as repo
from magic_collector.repositories import decks as decks_repo
from magic_collector.services import tile_images
from magic_collector.services.card_views import card_view
from magic_collector.services.errors import ServiceError
from magic_collector.services.pricing import rows_value

SORT_MODES = ("collector_number", "color", "rarity", "price")
VIEW_STYLES = ("grid", "list")


class BinderError(ServiceError):
    """A binder or pool request that cannot be done."""


# --- The pool: quantities ---------------------------------------------------------


def get_quantities(session: Session, card_id: str, *, owner: int | None) -> tuple[int, int]:
    """Pool quantities of a card as ``(non-foil, foil)``."""
    return repo.card_quantities(session, card_id, owner=owner)


def add_to_pool(
    session: Session,
    card_id: str,
    quantity: int,
    is_foil: bool = False,
    group_id: int | None = None,
    *,
    owner: int,
) -> None:
    """Add ``quantity`` copies to the pool.

    When ``group_id`` names a custom binder the card also becomes a member of
    it. Ownership itself is always recorded once, in the pool.
    """
    if group_id is not None:
        require_group(session, group_id, owner=owner)
    entry = repo.get_entry(session, card_id, is_foil, owner=owner)
    if entry is None:
        repo.add_entry(session, card_id, quantity, is_foil, owner=owner)
    else:
        entry.quantity = (entry.quantity or 0) + quantity
        entry.updated_at = func.current_timestamp()
    _record_membership(session, group_id, card_id, owner=owner)


def ensure_minimum(
    session: Session,
    card_id: str,
    min_quantity: int = 1,
    is_foil: bool = False,
    group_id: int | None = None,
    *,
    owner: int,
) -> None:
    """Make the pool hold at least ``min_quantity`` copies without inflating repeats."""
    entry = repo.get_entry(session, card_id, is_foil, owner=owner)
    if entry is None:
        repo.add_entry(session, card_id, min_quantity, is_foil, owner=owner)
    elif (entry.quantity or 0) < min_quantity:
        entry.quantity = min_quantity
        entry.updated_at = func.current_timestamp()
    _record_membership(session, group_id, card_id, owner=owner)


def ensure_in_pool(
    session: Session,
    card_id: str,
    is_foil: bool = False,
    min_quantity: int = 1,
    *,
    owner: int,
) -> bool:
    """Insert the card at ``min_quantity`` only when that finish is absent.

    Used by the idempotent "add the full set". Returns True when a row was added.
    """
    if repo.get_entry(session, card_id, is_foil, owner=owner) is not None:
        return False
    repo.add_entry(session, card_id, min_quantity, is_foil, owner=owner)
    repo.touch_group(session, None, owner=owner)
    return True


def set_quantity(
    session: Session,
    card_id: str,
    quantity: int,
    is_foil: bool = False,
    group_id: int | None = None,
    *,
    owner: int,
) -> int:
    """Set the exact pool quantity of one finish; ``quantity <= 0`` removes the row.

    A quantity edit changes ownership only. It never adds or removes binder
    membership, except when no copy is left in either finish: the card then
    leaves the collection completely, binders included. Returns the new quantity.
    """
    if group_id is not None:
        require_group(session, group_id, owner=owner)
    if quantity <= 0:
        repo.delete_entry(session, card_id, is_foil, owner=owner)
        if repo.has_entries(session, card_id, owner=owner):
            repo.touch_group(session, group_id, owner=owner)
        else:
            remove_completely(session, card_id, owner=owner)
        return 0
    entry = repo.get_entry(session, card_id, is_foil, owner=owner)
    if entry is None:
        repo.add_entry(session, card_id, quantity, is_foil, owner=owner)
    else:
        entry.quantity = quantity
        entry.updated_at = func.current_timestamp()
    repo.touch_group(session, group_id, owner=owner)
    return quantity


def remove_completely(session: Session, card_id: str, *, owner: int) -> None:
    """Remove a card's whole ownership and every binder membership."""
    group_ids = repo.binder_ids_of_card(session, card_id, owner=owner)
    repo.delete_card_entries(session, card_id, owner=owner)
    for group_id in group_ids:
        repo.touch_group(session, group_id, owner=owner)
    repo.touch_group(session, None, owner=owner)


def clear(session: Session, *, owner: int) -> int:
    """Empty the pool and every binder; returns how many pool rows were removed."""
    return repo.clear_pool(session, owner=owner)


# --- Binders: membership ----------------------------------------------------------


def _record_membership(session: Session, group_id: int | None, card_id: str, *, owner: int) -> None:
    if repo.is_custom_binder(session, group_id, owner=owner):
        assert group_id is not None  # noqa: S101 - narrowed by is_custom_binder
        repo.add_membership(session, group_id, card_id, owner=owner)
    repo.touch_group(session, group_id, owner=owner)


def add_membership(session: Session, group_id: int, card_id: str, *, owner: int) -> None:
    """Make a card a member of a custom binder (no-op for other groups)."""
    if repo.is_custom_binder(session, group_id, owner=owner):
        repo.add_membership(session, group_id, card_id, owner=owner)


def is_custom_binder(session: Session, group_id: int | None, *, owner: int | None) -> bool:
    """True when ``group_id`` is a custom binder."""
    return repo.is_custom_binder(session, group_id, owner=owner)


def touch_binder(session: Session, group_id: int | None, *, owner: int) -> None:
    """Stamp a binder (None: My Collection) as changed now."""
    repo.touch_group(session, group_id, owner=owner)


def pick_card_into_binder(session: Session, group_id: int, card_id: str, *, owner: int) -> None:
    """Hand-pick an owned pool card into a binder (membership only)."""
    require_group(session, group_id, owner=owner)
    if not repo.is_custom_binder(session, group_id, owner=owner):
        raise BinderError("Not a custom binder")
    non_foil, foil = repo.card_quantities(session, card_id, owner=owner)
    if non_foil + foil <= 0:
        raise BinderError("Card is not in My Collection")
    repo.add_membership(session, group_id, card_id, owner=owner)
    repo.touch_group(session, group_id, owner=owner)


def unpick_card_from_binder(session: Session, group_id: int, card_id: str, *, owner: int) -> None:
    """Remove a card from a binder. Membership only; pool ownership is kept."""
    require_group(session, group_id, owner=owner)
    if not repo.is_custom_binder(session, group_id, owner=owner):
        raise BinderError("Not a custom binder")
    repo.remove_membership(session, group_id, card_id, owner=owner)
    repo.touch_group(session, group_id, owner=owner)


# --- Binders: create, edit, delete --------------------------------------------------


def ensure_default_group(session: Session, *, owner: int) -> int:
    """The owner's My Collection, created when the owner has none yet (a new user)."""
    group_id = repo.default_group_id(session, owner=owner)
    if group_id is None:
        group_id = repo.create_group(session, repo.DEFAULT_GROUP_NAME, owner=owner)
    return group_id


def require_group(session: Session, group_id: int, *, owner: int | None) -> None:
    """Raise ``BinderError`` (404) unless the group is one of the owner's."""
    if repo.get_group(session, group_id, owner=owner) is None:
        raise BinderError("Collection group not found", 404)


def create_binder(session: Session, name: str, image_url: str | None = None, *, owner: int) -> int:
    """Create a custom binder with an optional tile image URL; returns its id.

    Raises :class:`TileImageRefused` for an upload URL that is not the owner's.
    """
    tile_images.check_tile_url(session, image_url, owner=owner)
    group_id = repo.create_group(session, name, owner=owner)
    _write_binder_image(session, group_id, image_url, owner=owner)
    return group_id


def update_binder(
    session: Session,
    group_id: int,
    name: str,
    image_url: str | None,
    *,
    owner: int,
) -> list[str]:
    """Rename a binder and set its tile image; returns the upload URLs it released.

    Raises :class:`TileImageRefused` for an upload URL that is not the owner's.
    The caller deletes the released files after the commit (``web/uploads.discard``).
    """
    require_group(session, group_id, owner=owner)
    tile_images.check_tile_url(session, image_url, owner=owner)
    repo.rename_group(session, group_id, name, owner=owner)
    return _write_binder_image(session, group_id, image_url, owner=owner)


def set_uploaded_binder_image(
    session: Session, group_id: int, image_url: str, *, owner: int
) -> list[str]:
    """Store the URL the app has just made for this binder's upload (not checked).

    Only for the URL ``web/uploads.store`` returned; user input goes through
    :func:`create_binder` or :func:`update_binder`. Returns the upload URLs it
    released (the image it replaced, when no row uses that any more).
    """
    return _write_binder_image(session, group_id, image_url, owner=owner)


def _write_binder_image(
    session: Session, group_id: int, image_url: str | None, *, owner: int
) -> list[str]:
    """Set a binder's tile image (and its card); returns the upload URLs released."""
    group = repo.get_group(session, group_id, owner=owner)
    old_url = group.image_url if group else None
    repo.set_group_image(
        session, group_id, image_url, card_id_from_image_url(image_url), owner=owner
    )
    return tile_images.released_uploads(session, [old_url] if old_url != image_url else [])


def delete_binder(session: Session, group_id: int, *, owner: int) -> list[str]:
    """Delete a binder and its membership; returns the upload URLs it released.

    Pool ownership is never changed. Deleting a binder that is already gone (or
    is someone else's) changes nothing. The caller deletes the released files
    after the commit (``web/uploads.discard``).
    """
    if group_id == repo.default_group_id(session, owner=owner):
        raise BinderError('The default "My Collection" group cannot be deleted.')
    image_url = _delete_group_keeping_image_url(session, group_id, owner=owner)
    return tile_images.released_uploads(session, [image_url])


def delete_binders(session: Session, group_ids: list[int], *, owner: int) -> tuple[int, list[str]]:
    """Delete several binders and their membership.

    Returns how many were deleted and the upload URLs they released (the caller
    deletes those files after the commit). My Collection, binders that are gone
    and other users' binders are skipped without an error, as
    :func:`delete_binder` treats a missing binder. Pool ownership is never changed.
    """
    deleted = 0
    image_urls: list[str | None] = []
    for group_id in group_ids:
        if repo.is_custom_binder(session, group_id, owner=owner):
            image_urls.append(_delete_group_keeping_image_url(session, group_id, owner=owner))
            deleted += 1
    return deleted, tile_images.released_uploads(session, image_urls)


def _delete_group_keeping_image_url(session: Session, group_id: int, *, owner: int) -> str | None:
    """Delete one of the owner's binders (no-op when missing); returns its tile URL."""
    group = repo.get_group(session, group_id, owner=owner)
    image_url = group.image_url if group else None
    repo.delete_group(session, group_id, owner=owner)
    return image_url


# --- Views --------------------------------------------------------------------------


def sidebar_context(session: Session, *, owner: int | None) -> dict[str, Any]:
    """Navigation data for the shell: binders with counts, and the pool and deck totals."""
    default_id = repo.default_group_id(session, owner=owner)
    total_cards, total_unique, _names = repo.pool_totals(session, owner=owner)

    binders: list[dict[str, Any]] = []
    default_binder: dict[str, Any] | None = None
    for group_id, name, image_url, _card_id, _artist in repo.list_binders(session, owner=owner):
        if group_id == default_id:
            card_count, unique_count = total_cards, total_unique
        else:
            card_count, unique_count = repo.binder_stats(session, group_id, owner=owner)
        item = {
            "id": group_id,
            "name": name,
            "image_url": image_url,
            "card_count": card_count,
            "unique_count": unique_count,
        }
        if name == repo.DEFAULT_GROUP_NAME:
            default_binder = item
        else:
            binders.append(item)
    return {
        "sidebar_binders": binders,
        "sidebar_default_binder": default_binder,
        "sidebar_total_cards": total_cards,
        "sidebar_total_unique": total_unique,
        "sidebar_deck_count": decks_repo.count_decks(session, owner=owner),
    }


def is_my_collection(session: Session, group_id: int, *, owner: int | None) -> bool:
    """Whether ``group_id`` is the owner's My Collection (the pool, not a binder)."""
    return group_id == repo.default_group_id(session, owner=owner)


def overview(
    session: Session,
    currency: str,
    perspective: str = "set",
    sort: str | None = None,
    direction: str = "asc",
    *,
    owner: int | None,
) -> dict[str, Any]:
    """Template context of ``/collection``: the stats, the binders and the "By" table.

    My Collection is the pool, not a binder: it feeds the stats and is left out
    of the binders. ``perspective`` picks the table rows (see
    :func:`breakdown`); ``sort`` and ``direction`` order them (no sort: the
    perspective's default order). Counts and values come from the single pool only.
    """
    default_id = repo.default_group_id(session, owner=owner)
    total_cards, _printings, total_unique = repo.pool_totals(session, owner=owner)

    binders: list[dict[str, Any]] = []
    for group_id, name, image_url, image_card_id, image_artist in repo.list_binders(
        session, recent_first=True, owner=owner
    ):
        if group_id == default_id:
            continue
        total_qty, unique_count = repo.binder_stats(session, group_id, owner=owner)
        binders.append(
            {
                "id": group_id,
                "name": name,
                "image_url": image_url,
                "image_card_id": image_card_id,
                "image_artist": image_artist,
                "unique_count": unique_count,
                "total_qty": total_qty,
                "value": rows_value(
                    session, repo.binder_value_rows(session, group_id, owner=owner), currency
                ),
            }
        )

    return {
        "binders": binders,
        "perspective": perspective,
        "rows": sort_breakdown_rows(
            breakdown(session, perspective, currency, owner=owner), sort, direction
        ),
        "total_cards": total_cards,
        "total_unique": total_unique,
        "total_collection_value": rows_value(
            session, repo.pool_value_rows(session, owner=owner), currency
        ),
        "binder_count": len(binders),
    }


def breakdown(
    session: Session, perspective: str, currency: str, *, owner: int | None
) -> list[dict[str, Any]]:
    """The rows of the "By" table, in the perspective's default order.

    Every row has ``key``, ``name``, ``unique`` (cards), ``total`` (copies),
    ``value`` and ``params``: the ``/collection/owned`` search that lists the
    row's cards, or None when no search can (the Other card type). Set rows
    add ``code``, ``icon_svg_uri``, ``released_at``, ``card_count`` and
    ``owned_unique``. Only rows with owned cards appear.
    """
    if perspective == "set":
        return _set_rows(session, currency, owner=owner)

    rows: dict[str, dict[str, Any]] = {}
    for card, regular, foil in repo.pool_cards(session, owner=owner):
        value = rows_value(
            session,
            [(card.name, card.prices, regular, False), (card.name, card.prices, foil, True)],
            currency,
        )
        if perspective == "rarity":
            keys = [perspectives.rarity_tier(card.rarity, card.type_line)]
        elif perspective == "type":
            keys = perspectives.main_types(card.type_line)
        else:
            identity = parse_json_or_none(card.color_identity) or []
            keys = [perspectives.color_key(identity)]
        for key in keys:
            row = rows.setdefault(key, _bucket_row(perspective, key))
            row["unique"] += 1
            row["total"] += regular + foil
            row["value"] += value
    if perspective == "rarity":
        return sorted(rows.values(), key=lambda row: perspectives.rarity_order(row["key"]))
    if perspective == "type":
        return sorted(rows.values(), key=lambda row: perspectives.type_order(row["key"]))
    return sorted(rows.values(), key=lambda row: perspectives.color_order(row["key"]))


def _bucket_row(perspective: str, key: str) -> dict[str, Any]:
    """An empty rarity, type or color row with its name and owned-cards search."""
    params: dict[str, str] | None
    if perspective == "rarity":
        name = perspectives.rarity_label(key)
        params = {"type": "Basic Land"} if key == "land" else ({"rarity": key} if key else None)
    elif perspective == "type":
        name = key
        params = None if key == perspectives.OTHER_TYPE else {"type": key}
    else:
        name = perspectives.color_name(key)
        params = {"colors": ",".join(key) or "C", "color_mode": "exact"}
    row: dict[str, Any] = {"key": key, "name": name, "unique": 0, "total": 0, "value": 0.0}
    row["params"] = params
    if perspective == "color":
        row["symbols"] = perspectives.color_symbols(key)
    return row


def _set_rows(session: Session, currency: str, *, owner: int | None) -> list[dict[str, Any]]:
    """The set perspective: every set in the pool, most copies first."""
    rows: list[dict[str, Any]] = []
    for code, name, icon, released, card_count, owned_unique, owned_qty in repo.sets_covered(
        session, owner=owner
    ):
        rows.append(
            {
                "key": code,
                "name": name,
                "code": code,
                "icon_svg_uri": icon,
                "released_at": released,
                "card_count": card_count,
                "owned_unique": owned_unique,
                "unique": owned_unique,
                "total": owned_qty,
                "value": rows_value(
                    session,
                    repo.pool_value_rows(session, set_code=code, owner=owner),
                    currency,
                ),
                "params": {"set": code},
            }
        )
    return rows


def binder_detail(
    session: Session,
    group_id: int,
    currency: str,
    sort_mode: str,
    *,
    owner: int | None,
) -> dict[str, Any] | None:
    """Template context of ``/collection/<id>``, or None when the group does not exist.

    My Collection is the pool itself; any other group is a view over the pool
    where membership selects the cards and the pool supplies the quantities.
    """
    header = repo.group_header(session, group_id, owner=owner)
    if header is None:
        return None
    is_default = header.id == repo.default_group_id(session, owner=owner)
    rows = (
        repo.pool_cards(session, owner=owner)
        if is_default
        else repo.binder_member_cards(session, group_id, owner=owner)
    )
    cards = [card_view(session, card, regular, foil, currency) for card, regular, foil in rows]
    return {
        "group": {
            "id": header.id,
            "name": header.name,
            "image_url": header.image_url or header.icon_svg_uri,
            "image_card_id": header.image_card_id,
            "image_artist": header.image_artist,
            "set_code": header.set_code,
            "is_default": is_default,
        },
        "cards": sort_binder_cards(cards, sort_mode),
        "total_unique": len(cards),
        "total_qty": sum(c["qty_regular"] + c["qty_foil"] for c in cards),
        "total_collection_value": sum(c["line_total"] for c in cards),
    }


@dataclass(frozen=True)
class MakeDeckResult:
    """Outcome of making a deck from a binder."""

    outcome: Literal["missing", "empty", "created"]
    deck_id: int | None = None


def make_deck_from_binder(session: Session, group_id: int, *, owner: int) -> MakeDeckResult:
    """Create a deck holding a binder's cards by name (quantities summed)."""
    group = repo.get_group(session, group_id, owner=owner)
    if group is None:
        return MakeDeckResult("missing")
    is_default = group_id == repo.default_group_id(session, owner=owner)
    rows = repo.deck_card_rows(session, None if is_default else group_id, owner=owner)
    if not rows:
        return MakeDeckResult("empty")

    image_url: str | None = None
    for _name, _total, image_uris in rows:
        parsed = parse_json_or_none(image_uris)
        if parsed and (parsed.get("art_crop") or parsed.get("normal") or parsed.get("large")):
            image_url = parsed.get("art_crop") or parsed.get("normal") or parsed.get("large")
            break

    deck_id = decks_repo.create_deck(
        session,
        name=f"Deck: {group.name}",
        description=f'Created from the "{group.name}" binder.',
        image_url=image_url,
        image_card_id=card_id_from_image_url(image_url),
        cards=[(name, int(total)) for name, total, _ in rows],
        owner=owner,
    )
    return MakeDeckResult("created", deck_id)


def deck_binder(session: Session, deck_name: str, *, owner: int) -> int:
    """The "Deck: <name>" binder for a deck, created when it does not exist yet."""
    group_name = f"Deck: {deck_name}"
    group = repo.find_custom_group_by_name(session, group_name, owner=owner)
    return group.id if group else repo.create_group(session, group_name, owner=owner)
