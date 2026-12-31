"""Deck reads: the deck list, the deck builder page, values and warnings.

Pure rules (grouping, warnings, mana curve, value) live in ``domain/deck_rules.py``.
Reads of owned rows take ``owner`` (ignored until ticket 29); reads of the shared
Scryfall catalog (prices, legalities, formats) do not. Changes live in
``services/decks.py``.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.deck_rules import (
    DECK_GROUP_LABELS,
    DECK_GROUP_MODES,
    UNTITLED_DECK_NAME,
    CardDetails,
    DeckRow,
    build_card_info,
    build_deck_rows,
    color_letters_from_identities,
    deck_curve,
    deck_value,
    deck_warnings,
    format_display_name,
    group_deck_rows,
    line_value,
    merge_deck_entries,
    order_formats,
)
from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.domain.mana import COLOR_ORDER
from magic_collector.models import Deck
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as collection_repo
from magic_collector.repositories import decks as repo
from magic_collector.repositories import search as search_repo
from magic_collector.schemas.responses import (
    DeckBuilderRow,
    DeckBuilderView,
    DeckWarningsResponse,
)
from magic_collector.services.errors import ServiceError
from magic_collector.services.preferences import CURRENCY_SYMBOLS
from magic_collector.services.pricing import price_with_fallback


class DeckNotFound(ServiceError):
    """The deck does not exist."""

    def __init__(self) -> None:
        super().__init__("Deck not found", status=404)


def require_deck(session: Session, deck_id: int, owner: int | None) -> Deck:
    deck = repo.get_deck(session, deck_id, owner=owner)
    if deck is None:
        raise DeckNotFound
    return deck


# --- Prices and values ----------------------------------------------------------------------


def best_prices(session: Session, names: Sequence[str], currency: str = "USD") -> dict[str, float]:
    """The non-foil price of the best printing of each name that has one.

    Names are normalized before lookup, so legacy "A-" deck names resolve to the
    normalized card; a card without a price of its own falls back to its twin's.
    Reads only the shared Scryfall catalog, so it takes no ``owner``.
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


def value_of(session: Session, deck_id: int, currency: str = "USD", *, owner: int | None) -> float:
    """Sum of best-printing price x quantity for every card of a deck (main and sideboard)."""
    totals = repo.name_totals(session, deck_id, owner=owner)
    return deck_value(totals, best_prices(session, [name for name, _ in totals], currency))


# --- Deck list ----------------------------------------------------------------------------------


def deck_list(session: Session, currency: str, *, owner: int | None) -> list[dict[str, Any]]:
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
    session: Session, deck_id: int, currency: str = "USD", *, owner: int | None
) -> list[DeckRow]:
    """Rows of the deck builder: per (name, zone) with the best printing's details,
    copies owned by name, price and cover image."""
    entries = repo.card_entries(session, deck_id, owner=owner)
    if not entries:
        return []
    merged = merge_deck_entries(entries)
    names = list(dict.fromkeys(n for n, _, _ in merged if n))
    best: dict[str | None, CardDetails] = {}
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


def color_letters(session: Session, deck_id: int, *, owner: int | None) -> str:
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
    """The formats found in stored card legalities, ordered (shared catalog, no ``owner``)."""
    return order_formats(cards_repo.stored_format_keys(session))


def warnings_for(
    session: Session,
    format_name: str | None,
    main_cards: Sequence[DeckRow],
    side_cards: Sequence[DeckRow],
) -> list[str]:
    """Non-blocking playability warnings for a deck in the given format.

    The rows come from an owner-scoped read; legalities are shared catalog data,
    so it takes no ``owner``.
    """
    names = sorted({r["name"] for r in [*main_cards, *side_cards] if r["name"]})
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
    owner: int | None,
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
    missing_names = sorted({r["name"] for r in rows if r["missing"] and r["name"]})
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
        "value": value_of(session, deck_id, currency, owner=owner),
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


def new_deck_page(session: Session, *, owner: int | None) -> dict[str, Any]:
    """Template context of ``/deck/new``: an unsaved template deck."""
    deck_data = {
        "id": None,
        "name": UNTITLED_DECK_NAME,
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
    owner: int | None,
) -> DeckWarningsResponse:
    """Playability warnings for a format without saving the deck; raises :class:`DeckNotFound`."""
    deck = require_deck(session, deck_id, owner)
    format_name = deck.format if format_override is None else format_override
    rows = card_rows(session, deck_id, currency, owner=owner)
    main_cards = [r for r in rows if not r["is_sideboard"]]
    side_cards = [r for r in rows if r["is_sideboard"]]
    return DeckWarningsResponse(
        warnings=warnings_for(session, format_name, main_cards, side_cards), format=format_name
    )


# --- The deck builder view (ADR 0009) ---------------------------------------------------------


def _builder_row(row: DeckRow) -> DeckBuilderRow:
    name = row["name"] or ""
    return DeckBuilderRow(
        name=name,
        quantity=row["quantity"],
        mana_cost=row["mana_cost"],
        type_line=row["type_line"],
        price=row["price"],
        line_value=line_value(row["price"], row["quantity"]),
    )


def builder_view(
    session: Session, deck_id: int, currency: str, *, owner: int | None
) -> DeckBuilderView:
    """The builder view of a saved deck; raises :class:`DeckNotFound`."""
    deck = require_deck(session, deck_id, owner)
    rows = card_rows(session, deck_id, currency, owner=owner)
    main = [_builder_row(r) for r in rows if not r["is_sideboard"]]
    side = [_builder_row(r) for r in rows if r["is_sideboard"]]
    main_total = sum(r.quantity for r in main)
    side_total = sum(r.quantity for r in side)
    return DeckBuilderView(
        id=deck.id,
        is_new=False,
        name=deck.name,
        format=deck.format or "",
        main=main,
        sideboard=side,
        main_total=main_total,
        side_total=side_total,
        total_cards=main_total + side_total,
        value=value_of(session, deck_id, currency, owner=owner),
        currency_symbol=CURRENCY_SYMBOLS[currency],
    )


def new_builder_view(currency: str) -> DeckBuilderView:
    """The builder view of an unsaved new deck: empty, stored nowhere."""
    return DeckBuilderView(
        id=None,
        is_new=True,
        name=UNTITLED_DECK_NAME,
        format="",
        main=[],
        sideboard=[],
        main_total=0,
        side_total=0,
        total_cards=0,
        value=0,
        currency_symbol=CURRENCY_SYMBOLS[currency],
    )
