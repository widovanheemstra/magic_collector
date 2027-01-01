"""Deck changes: create, rename, clear, delete, card rows, drafts, the editor form.

Functions take a ``Session`` and never commit; the caller wraps a write in
``db.unit_of_work()``. Cards missing from the local catalog are fetched from
Scryfall through ``catalog_sync`` before a deck uses them. Failures raise
:class:`ServiceError`. Every function works on one owner's decks (ticket 29):
another user's deck is ``DeckNotFound`` (404). Reads (the deck list and
builder page) live in ``services/deck_pages.py``.
"""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from magic_collector.domain.card_images import card_id_from_image_url
from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.deck_rules import CommanderRefused, added_quantity, marked_commanders
from magic_collector.domain.decklist import parse_decklist_text
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import decks as repo
from magic_collector.schemas.requests import (
    AddDeckRequest,
    DeckCardChange,
    DraftDeckRequest,
    UpdateDeckForm,
)
from magic_collector.schemas.responses import (
    DeckCardSavedResponse,
    DeckCollectionResponse,
    DeckSavedResponse,
    DraftSavedResponse,
)
from magic_collector.services import catalog_sync, collection, tile_images
from magic_collector.services.deck_pages import (
    DeckNotFound,
    builder_view,
    commanders_of,
    commanders_of_paste,
    require_deck,
)
from magic_collector.services.errors import ServiceError

__all__ = ["DeckNotFound"]

# --- Changes ----------------------------------------------------------------------------------------


def _missing_names(session: Session, names: Sequence[str]) -> list[str]:
    """Normalized names with no stored printing."""
    normalized = [n for n in (normalize_card_name(name) for name in names) if n]
    present = cards_repo.names_present(session, normalized)
    return [n for n in normalized if n not in present]


def _sync_missing(session: Session, names: Sequence[str]) -> list[str]:
    """Fetch the names missing locally from Scryfall; returns those still not found.

    The card catalog is shared between users, so this takes no ``owner``.

    Raises ``ScryfallRateLimited`` when Scryfall keeps answering 429.

    Call this before the first write of the request: the network wait (up to
    30 s on a 429) must not happen while the write lock is held, and each
    stored card commits the request session. ``tests/web/test_deck_scryfall_locking.py``
    fails when a write comes first.
    """
    missing = _missing_names(session, names)
    return catalog_sync.sync_missing_cards(missing) if missing else []


def _cover_from_card(session: Session, deck_id: int, name: str | None, *, owner: int) -> None:
    """Use the art of a card name as the deck cover."""
    card = cards_repo.best_printing_by_name(session, name) if name else None
    images = (card.image_uris if card else None) or {}
    repo.set_cover_from_url(
        session, deck_id, images.get("art_crop") or images.get("normal"), owner=owner
    )


def create_from_json(session: Session, request: AddDeckRequest, *, owner: int) -> int:
    """Create a deck from a JSON body; returns its id."""
    deck_id = repo.create_deck(
        session,
        name=request.name,
        description=request.description,
        format_name=request.format,
        owner=owner,
    )
    for lines, is_side in ((request.main_deck, False), (request.sideboard, True)):
        repo.add_cards(
            session,
            deck_id,
            [
                (name, line.quantity, is_side)
                for line in lines
                if (name := normalize_card_name(line.name)) is not None and name
            ],
            owner=owner,
        )
    return deck_id


def delete(session: Session, deck_id: int, *, owner: int) -> list[str]:
    """Delete a deck and its cards; returns the upload URLs it released.

    A deck that is already gone (or is someone else's) is a no-op. The caller
    deletes the released files after the commit (``web/uploads.discard``).
    """
    deck = repo.get_deck(session, deck_id, owner=owner)
    if deck is None:
        return []
    image_url = deck.image_url
    repo.delete_deck(session, deck_id, owner=owner)
    return tile_images.released_uploads(session, [image_url])


def delete_all(session: Session, *, owner: int) -> tuple[int, list[str]]:
    """Delete every deck; returns how many were deleted and the upload URLs they released."""
    image_urls = repo.deck_image_urls(session, owner=owner)
    count = repo.delete_all_decks(session, owner=owner)
    return count, tile_images.released_uploads(session, image_urls)


def clear(session: Session, deck_id: int, *, owner: int) -> None:
    """Remove every card from a deck, keeping the deck."""
    require_deck(session, deck_id, owner)
    repo.clear_cards(session, deck_id, owner=owner)
    repo.touch_deck(session, deck_id, owner=owner)


def rename(session: Session, deck_id: int, name: str, *, owner: int) -> None:
    """Rename a deck."""
    require_deck(session, deck_id, owner)
    repo.rename_deck(session, deck_id, name, owner=owner)


def set_card(
    session: Session,
    deck_id: int,
    change: DeckCardChange,
    currency: str,
    *,
    owner: int,
) -> DeckCardSavedResponse:
    """Set, remove or move one card row of a deck, by name.

    ``quantity <= 0`` removes the row; ``add`` puts the copies on top of the
    row instead of setting it. ``move`` relocates the card to the other
    zone: the destination row is set and the source row deleted together. A name
    not yet stored locally is fetched from Scryfall first.
    """
    require_deck(session, deck_id, owner)
    name = normalize_card_name(change.name) or ""
    if not name:
        raise ServiceError("Card name is required")
    require_deck(session, deck_id, owner)
    if _sync_missing(session, [name]):
        raise ServiceError(f'"{name}" not found on Scryfall')

    if change.quantity <= 0 and not change.add:
        repo.delete_card_row(session, deck_id, name, change.is_sideboard, owner=owner)
    else:
        row = repo.get_card_row(session, deck_id, name, change.is_sideboard, owner=owner)
        if row is None:
            repo.add_cards(
                session, deck_id, [(name, change.quantity, change.is_sideboard)], owner=owner
            )
        elif change.add:
            row.quantity = added_quantity(row.quantity, change.quantity)
        else:
            row.quantity = change.quantity
        if change.move:
            # A move must not leave a copy behind in the zone it came from.
            repo.delete_card_row(session, deck_id, name, not change.is_sideboard, owner=owner)

    deck = require_deck(session, deck_id, owner)
    if not deck.image_url:
        # The first added card's art becomes the cover until the user changes it.
        _cover_from_card(session, deck_id, name, owner=owner)
    repo.touch_deck(session, deck_id, owner=owner)
    view = builder_view(session, deck_id, currency, owner=owner)
    return DeckCardSavedResponse(
        main_total=view.main_total, side_total=view.side_total, value=view.value, view=view
    )


def save_draft(
    session: Session, request: DraftDeckRequest, currency: str = "USD", *, owner: int
) -> DraftSavedResponse:
    """Persist the unsaved template deck. Cards Scryfall does not know are dropped and reported.

    Raises :class:`TileImageRefused` for an upload URL that is not the owner's.
    """
    tile_images.check_tile_url(session, request.image_url, owner=owner)
    merged: dict[tuple[str, bool], int] = {}
    for line in request.cards:
        name = normalize_card_name(line.name)
        if name and line.quantity > 0:
            key = (name, line.is_sideboard)
            merged[key] = merged.get(key, 0) + line.quantity
    still_missing = _sync_missing(session, sorted({key[0] for key in merged}))
    merged = {k: q for k, q in merged.items() if k[0] not in set(still_missing)}

    deck_id = repo.create_deck(
        session,
        name=request.name,
        description=request.description,
        format_name=request.format,
        image_url=request.image_url,
        image_card_id=card_id_from_image_url(request.image_url),
        owner=owner,
    )
    repo.add_cards(
        session,
        deck_id,
        [(n, q, side) for (n, side), q in merged.items()],
        owner=owner,
        commanders=[n for n in (normalize_card_name(c) for c in request.commanders) if n],
    )
    if not request.image_url and merged:
        _cover_from_card(session, deck_id, sorted({key[0] for key in merged})[0], owner=owner)
    return DraftSavedResponse(
        deck_id=deck_id,
        missing_cards=sorted(still_missing),
        name=request.name,
        view=builder_view(session, deck_id, currency, owner=owner),
    )


def save_form(
    session: Session, form: UpdateDeckForm, *, owner: int
) -> tuple[DeckSavedResponse, list[str]]:
    """Create or update a deck from the editor form; also returns the upload URLs released.

    A header-only form updates name, description, format and image and leaves
    the cards. A form with card lists replaces the cards (or creates the deck);
    names Scryfall does not know are dropped and reported in ``missing_cards``.
    Raises :class:`TileImageRefused` for an upload URL that is not the owner's.
    The caller deletes the released files after the commit (``web/uploads.discard``).
    """
    if form.deck_id:
        require_deck(session, form.deck_id, owner)
    tile_images.check_tile_url(session, form.image_url, owner=owner)
    if form.header_only:
        if form.deck_id is None:
            raise ServiceError("Deck ID is required")
        repo.update_deck(
            session,
            form.deck_id,
            name=form.name,
            description=form.description,
            format_name=form.format,
            owner=owner,
        )
        released = _set_cover(session, form.deck_id, form.image_url, owner=owner)
        return DeckSavedResponse(message="Deck updated", deck_id=form.deck_id), released

    main = parse_decklist_text(form.main_deck_text or "")
    side = parse_decklist_text(form.sideboard_text or "")
    names = sorted({str(card["name"]) for card in main + side})
    missing = _sync_missing(session, names)
    dropped = set(missing)
    main = [c for c in main if c["name"] not in dropped]
    side = [c for c in side if c["name"] not in dropped]

    if form.deck_id:
        deck_id = form.deck_id
        repo.update_deck(
            session,
            deck_id,
            name=form.name,
            description=form.description,
            format_name=form.format,
            owner=owner,
        )
        repo.clear_cards(session, deck_id, owner=owner)
    else:
        deck_id = repo.create_deck(
            session,
            name=form.name,
            description=form.description,
            format_name=form.format,
            owner=owner,
        )
    released = _set_cover(session, deck_id, form.image_url, owner=owner)
    repo.add_cards(
        session,
        deck_id,
        [(str(c["name"]), int(c["quantity"]), False) for c in main]
        + [(str(c["name"]), int(c["quantity"]), True) for c in side],
        owner=owner,
        commanders=commanders_of_paste(session, main, form.format),
    )
    action = "updated" if form.deck_id else "created"
    saved = DeckSavedResponse(
        message=f"Deck {action} successfully", deck_id=deck_id, missing_cards=missing
    )
    return saved, released


def set_commander(session: Session, deck_id: int, name: str, mark: bool, *, owner: int) -> None:
    """Mark (or unmark) a main-deck card as one of the deck's commanders.

    Raises :class:`DeckNotFound`, or :class:`ServiceError` for a card that is not in
    the main deck or a third commander (``deck_rules.marked_commanders``).
    """
    require_deck(session, deck_id, owner)
    wanted = normalize_card_name(name) or ""
    rows = repo.card_entries(session, deck_id, owner=owner)
    main_rows = {key: n for n, _q, side in rows if not side and (key := normalize_card_name(n))}
    current = commanders_of(session, deck_id, owner=owner)
    try:
        marked_commanders(current, set(main_rows), wanted, mark)
    except CommanderRefused as refused:
        raise ServiceError(str(refused)) from None
    stored = main_rows.get(wanted)
    if stored is not None:
        repo.set_commander(session, deck_id, stored, mark, owner=owner)
    repo.touch_deck(session, deck_id, owner=owner)


def set_uploaded_cover(session: Session, deck_id: int, image_url: str, *, owner: int) -> list[str]:
    """Use the URL the app has just made for this deck's upload as its cover (not checked).

    Only for the URL ``web/uploads.store`` returned; user input goes through
    :func:`save_form` or :func:`save_draft`. Returns the upload URLs released.
    """
    require_deck(session, deck_id, owner)
    return _set_cover(session, deck_id, image_url, owner=owner)


def set_cover_card(session: Session, deck_id: int, name: str, *, owner: int) -> list[str]:
    """Use the art of a card in the deck as its cover; returns the upload URLs released.

    The art crop of the card's best printing, as the tile picker stores it, with the
    card it came from (for the artist credit, C9). Raises :class:`DeckNotFound`, or
    :class:`ServiceError` for a card the deck does not hold or one without an image.
    """
    require_deck(session, deck_id, owner)
    wanted = normalize_card_name(name)
    held = {
        normalize_card_name(n) for n, _q, _s in repo.card_entries(session, deck_id, owner=owner)
    }
    if not wanted or wanted not in held:
        raise ServiceError(f"{name} is not in this deck")
    card = cards_repo.best_printing_by_name(session, wanted)
    images = (card.image_uris if card else None) or {}
    image_url = images.get("art_crop") or images.get("normal")
    if card is None or not image_url:
        raise ServiceError(f"{wanted} has no card image to use as the cover")
    old = repo.get_deck(session, deck_id, owner=owner)
    old_url = old.image_url if old else None
    repo.set_deck_image(session, deck_id, image_url, card.id, owner=owner)
    return tile_images.released_by_replacing(session, old_url, image_url)


def _set_cover(session: Session, deck_id: int, image_url: str | None, *, owner: int) -> list[str]:
    """Set a deck's cover from a URL; returns the upload URLs released by the change."""
    deck = repo.get_deck(session, deck_id, owner=owner)
    old_url = deck.image_url if deck else None
    repo.set_cover_from_url(session, deck_id, image_url, owner=owner)
    return tile_images.released_by_replacing(session, old_url, image_url)


def add_to_collection(session: Session, deck_id: int, *, owner: int) -> DeckCollectionResponse:
    """Make the pool hold the deck's cards, with membership in the "Deck: <name>" binder.

    A card already owned at or above the deck's quantity is left alone, so
    nothing is counted twice. Cards not stored locally are fetched from
    Scryfall; those still not found are reported and left out.
    """
    deck = require_deck(session, deck_id, owner)
    totals = repo.name_totals(session, deck_id, owner=owner)
    if not totals:
        raise ServiceError("This deck has no cards to add")
    merged: dict[str, int] = {}
    for raw_name, quantity in totals:  # legacy "A-" deck names merge into one
        key = normalize_card_name(raw_name) or raw_name
        merged[key] = merged.get(key, 0) + quantity
    missing = set(_sync_missing(session, list(merged)))

    group_id = collection.deck_binder(session, deck.name, owner=owner)
    added = 0
    for name, quantity in merged.items():
        if name in missing:
            continue
        card = cards_repo.best_printing_by_name(session, name)
        if card is None:
            missing.add(name)
            continue
        collection.ensure_minimum(
            session, card.id, min_quantity=quantity, is_foil=False, group_id=group_id, owner=owner
        )
        added += 1
    group_name = f"Deck: {deck.name}"
    return DeckCollectionResponse(
        group_id=group_id,
        group_name=group_name,
        added=added,
        missing_cards=sorted(missing),
        message=f'Added {added} card(s) to "{group_name}"',
    )
