"""Decks: the deck list, the deck builder page and every change to a deck.

Pure rules (grouping, warnings, mana curve, value) live in ``domain/deck_rules.py``
and ``domain/decklist.py``. Functions take a ``Session`` and never commit; the
caller wraps a write in ``db.unit_of_work()``. Cards missing from the local
catalog are fetched from Scryfall through ``catalog_sync`` before a deck uses
them. Failures raise :class:`ServiceError`. ``owner`` is ignored until ticket 29.
"""

import logging
from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from magic_collector.domain.card_images import card_id_from_image_url
from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.deck_rules import (
    DECK_GROUP_LABELS,
    DECK_GROUP_MODES,
    build_card_info,
    build_deck_rows,
    color_letters_from_identities,
    deck_curve,
    deck_value,
    deck_warnings,
    format_display_name,
    group_deck_rows,
    merge_deck_entries,
    order_formats,
)
from magic_collector.domain.decklist import parse_decklist_text
from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.domain.mana import COLOR_ORDER
from magic_collector.models import Deck
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as collection_repo
from magic_collector.repositories import decks as repo
from magic_collector.repositories import search as search_repo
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
    DeckWarningsResponse,
    DraftSavedResponse,
)
from magic_collector.services import catalog_sync, collection
from magic_collector.services.errors import ServiceError
from magic_collector.services.pricing import price_with_fallback

logger = logging.getLogger(__name__)


class DeckNotFound(ServiceError):
    """The deck does not exist."""

    def __init__(self) -> None:
        super().__init__("Deck not found", status=404)


def _require(session: Session, deck_id: int, owner: int | None = None) -> Deck:
    deck = repo.get_deck(session, deck_id, owner=owner)
    if deck is None:
        raise DeckNotFound
    return deck


# --- Prices and values ----------------------------------------------------------------------


def best_prices(session: Session, names: Sequence[str], currency: str = "USD") -> dict[str, float]:
    """The non-foil price of the best printing of each name that has one.

    Names are normalized before lookup, so legacy "A-" deck names resolve to the
    normalized card; a card without a price of its own falls back to its twin's.
    """
    keys = list(dict.fromkeys(n for n in (normalize_card_name(name) for name in names) if n))
    prices: dict[str, float] = {}
    for key, card in cards_repo.best_by_names(session, keys).items():
        price = price_with_fallback(session, key, card.prices, False, currency)
        if price:
            prices[key] = price
    return {
        name: prices[normalized]
        for name in names
        if (normalized := normalize_card_name(name)) in prices
    }


def value_of(session: Session, deck_id: int, currency: str = "USD") -> float:
    """Sum of best-printing price x quantity for every card of a deck (main and sideboard)."""
    totals = repo.name_totals(session, deck_id)
    return deck_value(totals, best_prices(session, [name for name, _ in totals], currency))


# --- Deck list ----------------------------------------------------------------------------------


def deck_list(session: Session, currency: str, *, owner: int | None = None) -> list[dict[str, Any]]:
    """Every deck with its totals, value, ownership and colour pips (template ``decks.html``)."""
    main_by_deck: dict[int, list[tuple[str, int]]] = {}
    side_by_deck: dict[int, list[tuple[str, int]]] = {}
    names: list[str] = []
    for deck_id, raw_name, quantity, is_side in repo.all_card_entries(session, owner=owner):
        name = normalize_card_name(raw_name) or raw_name
        (side_by_deck if is_side else main_by_deck).setdefault(deck_id, []).append((name, quantity))
        names.append(name)
    unique_names = list(dict.fromkeys(names))
    prices = best_prices(session, names, currency)
    owned_by_name = collection_repo.owned_by_names(session, owner=owner)
    first_identity = cards_repo.first_color_identity_by_name(session, unique_names)

    decks = []
    for deck, artist in repo.list_decks(session, owner=owner):
        main = main_by_deck.get(deck.id, [])
        side = side_by_deck.get(deck.id, [])
        totals: dict[str, int] = {}
        for name, quantity in main + side:
            totals[name] = totals.get(name, 0) + quantity
        required = sum(totals.values())
        owned = sum(min(owned_by_name.get(name, 0), q) for name, q in totals.items())
        letters = {
            letter
            for name, _q in main + side
            for letter in parse_json_or_none(first_identity.get(name)) or []
            if letter in COLOR_ORDER
        }
        decks.append(
            {
                "id": deck.id,
                "name": deck.name,
                "description": deck.description,
                "format": deck.format,
                "image_url": deck.image_url,
                "image_card_id": deck.image_card_id,
                "image_artist": artist,
                "created_at": deck.created_at,
                "updated_at": deck.updated_at,
                "main_deck": main,
                "sideboard": side,
                "value": sum(prices[n] * q for n, q in totals.items() if n in prices),
                "main_total": sum(q for _, q in main),
                "side_total": sum(q for _, q in side),
                "total_cards": required,
                "owned_copies": owned,
                "missing": [n for n in totals if n not in owned_by_name],
                "pct": (owned / required * 100) if required else 0,
                "colors": "".join(sorted(letters, key=COLOR_ORDER.index)),
            }
        )
    return decks


# --- Deck builder page ----------------------------------------------------------------------------


def card_rows(
    session: Session, deck_id: int, currency: str = "USD", *, owner: int | None = None
) -> list[dict[str, Any]]:
    """Rows of the deck builder: per (name, zone) with the best printing's details,
    copies owned by name, price and cover image."""
    entries = repo.card_entries(session, deck_id, owner=owner)
    if not entries:
        return []
    merged = merge_deck_entries(entries)
    names = list(dict.fromkeys(n for n, _, _ in merged if n))
    best: dict[str | None, dict[str, Any]] = {}
    for name, card in cards_repo.best_by_names(session, names).items():
        images = card.image_uris or {}
        best[name] = {
            "name": name,
            "type_line": card.type_line,
            "mana_cost": card.mana_cost,
            "cmc": card.cmc or 0,
            "price": price_with_fallback(session, name, card.prices, False, currency),
            "image": images.get("normal") or images.get("small") or images.get("art_crop"),
            "colors": card.colors or [],
        }
    owned: dict[str | None, int] = {
        name: total
        for name, total in collection_repo.owned_by_names(session, names, owner=owner).items()
    }
    existing = cards_repo.names_present(session, names)
    return build_deck_rows(merged, best, owned, existing)


def color_letters(session: Session, deck_id: int, *, owner: int | None = None) -> str:
    """The distinct WUBRG colour letters across a deck's cards, in WUBRG order."""
    names = list(
        dict.fromkeys(
            n
            for n in (
                normalize_card_name(name)
                for name, _q, _s in repo.card_entries(session, deck_id, owner=owner)
            )
            if n
        )
    )
    if not names:
        return ""
    return color_letters_from_identities(cards_repo.distinct_color_identities(session, names))


def stored_formats(session: Session) -> list[str]:
    """The formats found in stored card legalities, ordered."""
    return order_formats(cards_repo.stored_format_keys(session))


def warnings_for(
    session: Session,
    format_name: str | None,
    main_cards: Sequence[dict[str, Any]],
    side_cards: Sequence[dict[str, Any]],
) -> list[Any]:
    """Non-blocking playability warnings for a deck in the given format."""
    names = sorted({r["name"] for r in [*main_cards, *side_cards]})
    info = build_card_info(cards_repo.legality_rows(session, names))
    return deck_warnings(format_name, main_cards, side_cards, info)


def _set_picker(session: Session, *, owner: int | None) -> list[dict[str, Any]]:
    return [
        {"code": code, "name": name, "owned": owned}
        for code, name, owned in search_repo.set_picker_rows(session, owner=owner)
    ]


def _empty_checks(group_mode: str) -> dict[str, Any]:
    return {
        "group_mode": group_mode,
        "group_label": DECK_GROUP_LABELS[group_mode],
        "group_options": [(m, DECK_GROUP_LABELS[m]) for m in DECK_GROUP_MODES],
    }


def deck_page(
    session: Session,
    deck_id: int,
    currency: str,
    group_mode: str,
    missing: list[str],
    *,
    owner: int | None = None,
) -> dict[str, Any]:
    """Template context of ``/deck/<id>``; raises :class:`DeckNotFound`."""
    found = repo.deck_with_artist(session, deck_id, owner=owner)
    if found is None:
        raise DeckNotFound
    deck, artist = found
    rows = card_rows(session, deck_id, currency, owner=owner)
    if group_mode not in DECK_GROUP_MODES:
        group_mode = "type"
    main_cards = [r for r in rows if not r["is_sideboard"]]
    side_cards = [r for r in rows if r["is_sideboard"]]
    main_total = sum(r["quantity"] for r in main_cards)
    side_total = sum(r["quantity"] for r in side_cards)
    required = main_total + side_total
    owned_copies = sum(min(r["in_collection"], r["quantity"]) for r in rows if not r["missing"])
    missing_names = sorted({r["name"] for r in rows if r["missing"]})
    unique_cards = len({r["name"] for r in rows})
    colors = color_letters(session, deck_id, owner=owner)
    preview = next(
        (r["image"] for r in sorted(rows, key=lambda r: -r["quantity"]) if r["image"]),
        deck.image_url,
    )
    stored = stored_formats(session)
    format_options = [(f, format_display_name(f)) for f in stored]
    if deck.format and not any(deck.format.lower() == f.lower() for f in stored):
        format_options.append((deck.format, deck.format))
    deck_data = {
        "id": deck.id,
        "name": deck.name,
        "description": deck.description,
        "format": deck.format,
        "image_url": deck.image_url,
        "image_card_id": deck.image_card_id,
        "image_artist": artist,
        "created_at": deck.created_at,
        "updated_at": deck.updated_at,
        "main_cards": main_cards,
        "side_cards": side_cards,
        "main_total": main_total,
        "side_total": side_total,
        "total_cards": required,
        "unique_cards": unique_cards,
        "owned_copies": owned_copies,
        "missing_names": missing_names,
        "value": value_of(session, deck_id, currency),
        "colors": colors,
        "main_groups": group_deck_rows(main_cards, group_mode),
        "side_groups": group_deck_rows(side_cards, group_mode),
        "curve": deck_curve(rows),
        "preview": preview,
        "checks": [
            f"{required} cards · {unique_cards} unique",
            f"Colors: {' · '.join(colors)}" if colors else "Colorless deck",
            (
                f"{len(missing_names)} missing from your collection"
                if missing_names
                else "All cards owned"
            ),
        ],
        "warnings": warnings_for(session, deck.format, main_cards, side_cards),
        "format_options": format_options,
        "pct": (owned_copies / required * 100) if required else 0,
        **_empty_checks(group_mode),
    }
    return {
        "deck": deck_data,
        "missing_cards": missing,
        "all_sets": _set_picker(session, owner=owner),
    }


def new_deck_page(session: Session, *, owner: int | None = None) -> dict[str, Any]:
    """Template context of ``/deck/new``: an unsaved template deck."""
    deck_data = {
        "id": None,
        "name": "Untitled deck",
        "description": None,
        "format": "",
        "image_url": None,
        "created_at": None,
        "updated_at": None,
        "main_cards": [],
        "side_cards": [],
        "main_total": 0,
        "side_total": 0,
        "total_cards": 0,
        "unique_cards": 0,
        "owned_copies": 0,
        "missing_names": [],
        "value": 0,
        "colors": [],
        "main_groups": [],
        "side_groups": [],
        "curve": [],
        "preview": None,
        "checks": ["0 cards · 0 unique", "Colorless deck", "All cards owned"],
        "warnings": [],
        "format_options": [(f, format_display_name(f)) for f in stored_formats(session)],
        "pct": 0,
        "is_new": True,
        **_empty_checks("type"),
    }
    return {"deck": deck_data, "missing_cards": [], "all_sets": _set_picker(session, owner=owner)}


def warnings_preview(
    session: Session,
    deck_id: int,
    currency: str,
    format_override: str | None,
    *,
    owner: int | None = None,
) -> DeckWarningsResponse:
    """Playability warnings for a format without saving the deck; raises :class:`DeckNotFound`."""
    deck = _require(session, deck_id, owner)
    format_name = deck.format if format_override is None else format_override
    rows = card_rows(session, deck_id, currency, owner=owner)
    main_cards = [r for r in rows if not r["is_sideboard"]]
    side_cards = [r for r in rows if r["is_sideboard"]]
    return DeckWarningsResponse(
        warnings=warnings_for(session, format_name, main_cards, side_cards), format=format_name
    )


# --- Changes ----------------------------------------------------------------------------------------


def _missing_names(session: Session, names: Sequence[str]) -> list[str]:
    """Normalized names with no stored printing."""
    normalized = [n for n in (normalize_card_name(name) for name in names) if n]
    present = cards_repo.names_present(session, normalized)
    return [n for n in normalized if n not in present]


def _sync_missing(session: Session, names: Sequence[str]) -> list[str]:
    """Fetch the names missing locally from Scryfall; returns those still not found.

    Raises ``ScryfallRateLimited`` when Scryfall keeps answering 429.

    Call this before the first write of the request: the network wait (up to
    30 s on a 429) must not happen while the write lock is held, and each
    stored card commits the request session. ``tests/web/test_deck_scryfall_locking.py``
    fails when a write comes first.
    """
    missing = _missing_names(session, names)
    return catalog_sync.sync_missing_cards(missing) if missing else []


def _cover_from_card(session: Session, deck_id: int, name: str | None) -> None:
    """Use the art of a card name as the deck cover."""
    card = cards_repo.best_printing_by_name(session, name) if name else None
    images = (card.image_uris if card else None) or {}
    repo.set_cover_from_url(session, deck_id, images.get("art_crop") or images.get("normal"))


def create_from_json(session: Session, request: AddDeckRequest, *, owner: int | None = None) -> int:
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
        )
    return deck_id


def delete(session: Session, deck_id: int, *, owner: int | None = None) -> None:
    """Delete a deck and its cards."""
    repo.delete_deck(session, deck_id, owner=owner)


def delete_all(session: Session, *, owner: int | None = None) -> int:
    """Delete every deck; returns how many were deleted."""
    return repo.delete_all_decks(session, owner=owner)


def clear(session: Session, deck_id: int, *, owner: int | None = None) -> None:
    """Remove every card from a deck, keeping the deck."""
    _require(session, deck_id, owner)
    repo.clear_cards(session, deck_id, owner=owner)
    repo.touch_deck(session, deck_id, owner=owner)


def rename(session: Session, deck_id: int, name: str, *, owner: int | None = None) -> None:
    """Rename a deck."""
    _require(session, deck_id, owner)
    repo.rename_deck(session, deck_id, name, owner=owner)


def set_card(
    session: Session,
    deck_id: int,
    change: DeckCardChange,
    currency: str,
    *,
    owner: int | None = None,
) -> DeckCardSavedResponse:
    """Set, remove or move one card row of a deck, by name.

    ``quantity <= 0`` removes the row. ``move`` relocates the card to the other
    zone: the destination row is set and the source row deleted together. A name
    not yet stored locally is fetched from Scryfall first.
    """
    name = normalize_card_name(change.name) or ""
    if not name:
        raise ServiceError("Card name is required")
    _require(session, deck_id, owner)
    if _sync_missing(session, [name]):
        raise ServiceError(f'"{name}" not found on Scryfall')

    if change.quantity <= 0:
        repo.delete_card_row(session, deck_id, name, change.is_sideboard, owner=owner)
    else:
        row = repo.get_card_row(session, deck_id, name, change.is_sideboard, owner=owner)
        if row is None:
            repo.add_cards(session, deck_id, [(name, change.quantity, change.is_sideboard)])
        else:
            row.quantity = change.quantity
        if change.move:
            # A move must not leave a copy behind in the zone it came from.
            repo.delete_card_row(session, deck_id, name, not change.is_sideboard, owner=owner)

    deck = _require(session, deck_id, owner)
    if not deck.image_url:
        # The first added card's art becomes the cover until the user changes it.
        _cover_from_card(session, deck_id, name)
    repo.touch_deck(session, deck_id, owner=owner)
    main_total, side_total = repo.zone_totals(session, deck_id, owner=owner)
    return DeckCardSavedResponse(
        main_total=main_total, side_total=side_total, value=value_of(session, deck_id, currency)
    )


def save_draft(
    session: Session, request: DraftDeckRequest, *, owner: int | None = None
) -> DraftSavedResponse:
    """Persist the unsaved template deck. Cards Scryfall does not know are dropped and reported."""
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
    repo.add_cards(session, deck_id, [(n, q, side) for (n, side), q in merged.items()])
    if not request.image_url and merged:
        _cover_from_card(session, deck_id, sorted({key[0] for key in merged})[0])
    return DraftSavedResponse(
        deck_id=deck_id, missing_cards=sorted(still_missing), name=request.name
    )


def save_form(
    session: Session, form: UpdateDeckForm, *, owner: int | None = None
) -> DeckSavedResponse:
    """Create or update a deck from the editor form.

    A header-only form updates name, description, format and image and leaves
    the cards. A form with card lists replaces the cards (or creates the deck);
    names Scryfall does not know are dropped and reported in ``missing_cards``.
    """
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
        repo.set_cover_from_url(session, form.deck_id, form.image_url, owner=owner)
        return DeckSavedResponse(message="Deck updated", deck_id=form.deck_id)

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
    repo.set_cover_from_url(session, deck_id, form.image_url, owner=owner)
    repo.add_cards(
        session,
        deck_id,
        [(str(c["name"]), int(c["quantity"]), False) for c in main]
        + [(str(c["name"]), int(c["quantity"]), True) for c in side],
        owner=owner,
    )
    action = "updated" if form.deck_id else "created"
    return DeckSavedResponse(
        message=f"Deck {action} successfully", deck_id=deck_id, missing_cards=missing
    )


def set_uploaded_cover(
    session: Session, deck_id: int, image_url: str, *, owner: int | None = None
) -> None:
    """Use an uploaded image as the deck cover."""
    repo.set_cover_from_url(session, deck_id, image_url, owner=owner)


def add_to_collection(
    session: Session, deck_id: int, *, owner: int | None = None
) -> DeckCollectionResponse:
    """Make the pool hold the deck's cards, with membership in the "Deck: <name>" binder.

    A card already owned at or above the deck's quantity is left alone, so
    nothing is counted twice. Cards not stored locally are fetched from
    Scryfall; those still not found are reported and left out.
    """
    deck = _require(session, deck_id, owner)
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
