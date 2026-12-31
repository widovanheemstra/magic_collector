"""Deck reads: the deck list, the deck builder page, values and warnings.

Pure rules (grouping, warnings, mana curve, value) live in ``domain/deck_rules.py``.
Reads of owned rows take ``owner`` (ignored until ticket 29); reads of the shared
Scryfall catalog (prices, legalities, formats) do not. Changes live in
``services/decks.py``.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from magic_collector.domain.card_images import (
    card_image_uris,
    image_credit_line,
    is_full_card_image,
)
from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.deck_rules import (
    DECK_GROUP_LABELS,
    DECK_GROUP_MODES,
    MAX_ROW_QUANTITY,
    UNTITLED_DECK_NAME,
    CardDetails,
    DeckRow,
    OwnStatus,
    apply_card_change,
    build_card_info,
    build_deck_rows,
    clean_deck_lines,
    color_letters_from_identities,
    deck_checks,
    deck_curve,
    deck_ownership,
    deck_preview,
    deck_value,
    deck_warnings,
    format_display_name,
    group_deck_rows,
    line_value,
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
from magic_collector.schemas.requests import MAX_DECK_ROWS, DraftViewRequest
from magic_collector.schemas.responses import (
    DeckBuilderCover,
    DeckBuilderCurveBar,
    DeckBuilderGroup,
    DeckBuilderOption,
    DeckBuilderOptions,
    DeckBuilderOwnership,
    DeckBuilderRow,
    DeckBuilderView,
    DeckBuilderZoneGroups,
    DeckWarningsResponse,
    DraftLine,
    DraftViewResponse,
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
    return _value_of_totals(session, repo.name_totals(session, deck_id, owner=owner), currency)


def _value_of_totals(session: Session, totals: Sequence[tuple[str, int]], currency: str) -> float:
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
    return rows_for_entries(
        session, repo.card_entries(session, deck_id, owner=owner), currency, owner=owner
    )


def rows_for_entries(
    session: Session,
    entries: Sequence[tuple[str, int, int | bool]],
    currency: str = "USD",
    *,
    owner: int | None,
) -> list[DeckRow]:
    """Builder rows for (name, quantity, is_sideboard) entries, stored or not."""
    if not entries:
        return []
    merged = merge_deck_entries(entries)
    names = list(dict.fromkeys(n for n, _, _ in merged if n))
    best: dict[str | None, CardDetails] = {}
    for name, card in cards_repo.best_by_names(session, names).items():
        images = card_image_uris(card.image_uris, card.card_faces)  # a double-faced card's front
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


def format_choices(session: Session, current: str | None) -> list[tuple[str, str]]:
    """The Edit dialog's formats: the stored ones, plus the deck's own when none matches."""
    stored = stored_formats(session)
    choices = [(f, format_display_name(f)) for f in stored]
    if current and not any(current.lower() == f.lower() for f in stored):
        choices.append((current, current))
    return choices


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


def set_picker(session: Session, *, owner: int | None) -> list[dict[str, Any]]:
    """The sets of the advanced-search form's set picker, with whether the owner has cards."""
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
    preview = deck_preview(rows, deck.image_url)
    format_options = format_choices(session, deck.format)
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
        "all_sets": set_picker(session, owner=owner),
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
    return {"deck": deck_data, "missing_cards": [], "all_sets": set_picker(session, owner=owner)}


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


def _builder_row(row: DeckRow, status: dict[str, OwnStatus]) -> DeckBuilderRow:
    name = row["name"] or ""
    return DeckBuilderRow(
        name=name,
        quantity=row["quantity"],
        mana_cost=row["mana_cost"],
        type_line=row["type_line"],
        price=row["price"],
        line_value=line_value(row["price"], row["quantity"]),
        own=row["in_collection"],
        status=status.get(name, "not_found"),
        # A whole card only: an art crop would need its artist credit next to it (C9).
        image=row["image"] if is_full_card_image(row["image"]) else None,
    )


def _zone_groups(rows: Sequence[DeckRow], mode: str) -> list[DeckBuilderGroup]:
    return [
        DeckBuilderGroup(title=g["title"], names=[r["name"] or "" for r in g["rows"]])
        for g in group_deck_rows(rows, mode)
    ]


def _cover(deck: Deck, artist: str | None) -> DeckBuilderCover | None:
    if not deck.image_url:
        return None
    # A card's image credits its artist (C9), as templates/_credit.html does.
    credit = image_credit_line(artist) if deck.image_card_id else None
    return DeckBuilderCover(
        url=deck.image_url, is_full_card=is_full_card_image(deck.image_url), credit=credit
    )


def _assemble_view(
    session: Session,
    rows: Sequence[DeckRow],
    *,
    deck_id: int | None,
    name: str,
    format_name: str,
    description: str,
    cover: DeckBuilderCover | None,
    value: float,
    currency: str,
) -> DeckBuilderView:
    """The builder view of some rows; every rule comes from ``domain/deck_rules``."""
    ownership = deck_ownership(rows)
    main_rows = [r for r in rows if not r["is_sideboard"]]
    side_rows = [r for r in rows if r["is_sideboard"]]
    main = [_builder_row(r, ownership["status"]) for r in main_rows]
    side = [_builder_row(r, ownership["status"]) for r in side_rows]
    main_total = sum(r.quantity for r in main)
    side_total = sum(r.quantity for r in side)
    names = list(dict.fromkeys(r["name"] for r in rows if r["name"]))
    colors = (
        color_letters_from_identities(cards_repo.distinct_color_identities(session, names))
        if names
        else ""
    )
    preview = deck_preview(rows, cover.url if cover else None)
    return DeckBuilderView(
        id=deck_id,
        is_new=deck_id is None,
        name=name,
        format=format_name,
        main=main,
        sideboard=side,
        main_total=main_total,
        side_total=side_total,
        total_cards=main_total + side_total,
        value=value,
        currency_symbol=CURRENCY_SYMBOLS[currency],
        description=description,
        cover=cover,
        colors=list(colors),
        groups={
            mode: DeckBuilderZoneGroups(
                main=_zone_groups(main_rows, mode), sideboard=_zone_groups(side_rows, mode)
            )
            for mode in DECK_GROUP_MODES
        },
        curve=[DeckBuilderCurveBar(**bar) for bar in deck_curve(rows)],
        ownership=DeckBuilderOwnership(
            owned_copies=ownership["owned_copies"],
            total_copies=ownership["total_copies"],
            pct=ownership["pct"],
            short=ownership["short"],
            not_found=ownership["not_found"],
        ),
        checks=deck_checks(ownership, unique=len(names), colors=colors),
        warnings=warnings_for(session, format_name, main_rows, side_rows),
        preview=preview,
    )


def builder_options(
    session: Session, format_name: str | None, group: str, missing: Sequence[str]
) -> DeckBuilderOptions:
    """The page's fixed options: formats, group modes, the chosen mode and missing cards."""
    return DeckBuilderOptions(
        formats=[
            DeckBuilderOption(value=v, label=label)
            for v, label in format_choices(session, format_name)
        ],
        group_modes=[
            DeckBuilderOption(value=m, label=DECK_GROUP_LABELS[m]) for m in DECK_GROUP_MODES
        ],
        group=group if group in DECK_GROUP_MODES else "type",
        missing_cards=list(missing),
    )


def builder_view(
    session: Session, deck_id: int, currency: str, *, owner: int | None
) -> DeckBuilderView:
    """The builder view of a saved deck; raises :class:`DeckNotFound`."""
    found = repo.deck_with_artist(session, deck_id, owner=owner)
    if found is None:
        raise DeckNotFound
    deck, artist = found
    return _assemble_view(
        session,
        card_rows(session, deck_id, currency, owner=owner),
        deck_id=deck.id,
        name=deck.name,
        format_name=deck.format or "",
        description=deck.description or "",
        cover=_cover(deck, artist),
        value=value_of(session, deck_id, currency, owner=owner),
        currency=currency,
    )


def builder_page(
    session: Session,
    deck_id: int,
    currency: str,
    group: str,
    missing: Sequence[str],
    *,
    owner: int | None,
) -> dict[str, Any]:
    """Template context of ``/deck/<id>/builder``; raises :class:`DeckNotFound`."""
    view = builder_view(session, deck_id, currency, owner=owner)
    return {
        "view": view.model_dump(),
        "options": builder_options(session, view.format, group, missing).model_dump(),
        "all_sets": set_picker(session, owner=owner),
    }


def draft_view(
    session: Session, request: DraftViewRequest, currency: str, *, owner: int | None
) -> DraftViewResponse:
    """Apply one change (or a pasted list) to an unsaved deck's lines and build their view.

    Stores nothing. Raises :class:`ServiceError` for a pasted list past the deck limits.
    Looks the names up in the local catalog only (never Scryfall): a name it does
    not know stays in the lines without a price, and ``save_draft`` reports it.
    """
    lines = [(c.name, c.quantity, c.is_sideboard) for c in request.cards]
    change = request.change
    if request.paste is not None:
        # A pasted list replaces the lines, as it replaces a saved deck's cards; it keeps
        # to the limits the request schema puts on the lines it sends back next time.
        merged = clean_deck_lines(
            [
                (str(c["name"]), c["quantity"], False)
                for c in parse_decklist_text(request.paste.main_deck_text)
            ]
            + [
                (str(c["name"]), c["quantity"], True)
                for c in parse_decklist_text(request.paste.sideboard_text)
            ]
        )
        if len(merged) > MAX_DECK_ROWS:
            raise ServiceError(f"A deck holds at most {MAX_DECK_ROWS} different cards")
        if any(q > MAX_ROW_QUANTITY for _n, q, _s in merged):
            raise ServiceError(f"A deck holds at most {MAX_ROW_QUANTITY:,} copies of a card")
    elif change is None:
        merged = clean_deck_lines(lines)
    else:
        merged = apply_card_change(
            lines,
            change.name,
            change.quantity,
            change.is_sideboard,
            move=change.move,
            add=change.add,
        )
    totals: dict[str, int] = {}
    for name, q, _side in merged:
        totals[name] = totals.get(name, 0) + q
    view = _assemble_view(
        session,
        rows_for_entries(session, merged, currency, owner=owner),
        deck_id=None,
        name=request.name,
        format_name=request.format,
        description=request.description,
        cover=None,  # a new deck shows no cover until it is saved (checklist 1.1)
        value=_value_of_totals(session, list(totals.items()), currency),
        currency=currency,
    )
    return DraftViewResponse(
        cards=[DraftLine(name=n, quantity=q, is_sideboard=side) for n, q, side in merged],
        view=view,
    )


def new_builder_view(session: Session, currency: str) -> DeckBuilderView:
    """The builder view of an unsaved new deck: empty, stored nowhere."""
    return _assemble_view(
        session,
        [],
        deck_id=None,
        name=UNTITLED_DECK_NAME,
        format_name="",
        description="",
        cover=None,
        value=0,
        currency=currency,
    )


def new_builder_page(session: Session, currency: str, *, owner: int | None) -> dict[str, Any]:
    """Template context of ``/deck/new/builder``."""
    return {
        "view": new_builder_view(session, currency).model_dump(),
        "options": builder_options(session, "", "type", []).model_dump(),
        "all_sets": set_picker(session, owner=owner),
    }
