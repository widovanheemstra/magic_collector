"""Browsing the catalog: the home overview, sets, a set's cards, card detail and name lookups.

Reads only, plus "add a whole set to the collection". Fetching from Scryfall
lives in ``catalog_sync``. Ownership facts are the ``owner``'s; an anonymous
visitor (``owner=None``) sees the catalog with nothing owned.
"""

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.sorting import collector_key
from magic_collector.integrations.scryfall import ScryfallError, ScryfallRateLimited
from magic_collector.models import Card, CardSet
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as collection_repo
from magic_collector.repositories import decks as decks_repo
from magic_collector.schemas.responses import CardPayload
from magic_collector.services import catalog_sync, collection
from magic_collector.services.card_views import card_view
from magic_collector.services.pricing import price_with_fallback, rows_value

logger = logging.getLogger(__name__)

SET_SORT_MODES = ("collector", "name", "price")
FORMAT_ORDER = (
    "standard",
    "pioneer",
    "modern",
    "legacy",
    "vintage",
    "commander",
    "pauper",
    "penny",
    "brawl",
    "future",
    "historic",
    "gladiator",
    "premodern",
    "predh",
    "alchemy",
    "explorer",
    "duel",
    "oldschool",
)
AUTOCOMPLETE_LIMIT = 8


def home_overview(session: Session, currency: str, *, owner: int | None) -> dict[str, Any]:
    """Template context of the home page: totals, collection value, recent cards and sets."""
    total_cards, total_unique, _names = collection_repo.pool_totals(session, owner=owner)
    value = rows_value(session, collection_repo.pool_value_rows(session, owner=owner), currency)
    recent_cards = [
        card_view(session, card, 0, 0, currency)
        for card in collection_repo.recent_pool_cards(session, 8, owner=owner)
    ]
    recent_sets = [
        {
            "code": card_set.code,
            "name": card_set.name,
            "released_at": card_set.released_at,
            "icon_svg_uri": card_set.icon_svg_uri,
            "synced_count": synced,
        }
        for card_set, synced in cards_repo.recent_sets(session, 6)
    ]
    return {
        "total_cards": total_cards,
        "total_unique": total_unique,
        "deck_count": decks_repo.count_decks(session, owner=owner),
        "db_cards": cards_repo.count_cards(session),
        "total_value": value,
        "recent_cards": recent_cards,
        "recent_sets": recent_sets,
    }


def sets_overview(session: Session, *, owner: int | None) -> dict[str, Any]:
    """Template context of ``/sets``: every set with owned and synced counts."""
    owned = cards_repo.owned_counts_by_set(session, owner=owner)
    synced = cards_repo.synced_counts(session)
    card_sets = cards_repo.list_sets(session)
    sets = []
    for card_set in card_sets:
        owned_unique, owned_qty = owned.get(card_set.code, (0, 0))
        sets.append(
            {
                "id": card_set.id,
                "code": card_set.code,
                "name": card_set.name,
                "set_type": card_set.set_type,
                "released_at": card_set.released_at,
                "card_count": card_set.card_count,
                "icon_svg_uri": card_set.icon_svg_uri,
                "foil_only": card_set.foil_only,
                "digital": card_set.digital,
                "owned_unique": owned_unique,
                "owned_qty": owned_qty,
                "synced": synced.get(card_set.code, 0),
            }
        )
    return {"sets": sets, "set_types": sorted({s.set_type for s in card_sets if s.set_type})}


def set_cards(
    session: Session,
    set_code: str,
    currency: str,
    sort_mode: str,
    owned_only: bool,
    *,
    owner: int | None,
) -> dict[str, Any] | None:
    """Template context of ``/cards/<set>``, or None when the set is unknown."""
    card_set = cards_repo.get_set_by_code(session, set_code)
    if card_set is None:
        return None
    if sort_mode not in SET_SORT_MODES:
        sort_mode = "collector"
    cards = [
        card_view(session, card, regular, foil, currency)
        for card, regular, foil in cards_repo.cards_in_set_with_quantities(
            session, set_code, owner=owner
        )
    ]
    if sort_mode == "name":
        cards.sort(key=lambda c: (c["name"] or "").lower())
    elif sort_mode == "price":
        cards.sort(key=lambda c: c["price"] or 0, reverse=True)
    else:
        cards.sort(key=collector_key)
    if owned_only:
        cards = [c for c in cards if c["qty_regular"] + c["qty_foil"] > 0]
    return {
        "set_info": {
            "code": card_set.code,
            "name": card_set.name,
            "set_type": card_set.set_type,
            "released_at": card_set.released_at,
            "card_count": card_set.card_count,
            "icon_svg_uri": card_set.icon_svg_uri,
            "digital": card_set.digital,
            "foil_only": card_set.foil_only,
            "nonfoil_only": card_set.nonfoil_only,
            "printed_size": card_set.printed_size,
        },
        "cards": cards,
        "total_owned": sum(c["qty_regular"] + c["qty_foil"] for c in cards),
        "sort_mode": sort_mode,
    }


@dataclass
class CardDetail:
    """Everything the card page shows about one printing."""

    card: Card
    set_info: CardSet | None
    non_foil_qty: int
    foil_qty: int
    card_faces_data: list[dict[str, Any]] | None
    other_printings: list[dict[str, Any]]
    groups_owned: list[dict[str, Any]]
    add_groups: list[dict[str, Any]]
    binder_picks: list[dict[str, Any]]
    decks_used: list[dict[str, Any]]
    legal_formats: list[str]
    non_legal_formats: list[tuple[str, str]]
    prices_strip: dict[str, float | None]
    scryfall_uri: str


def card_detail(
    session: Session, card_id: str, currency: str, *, owner: int | None
) -> CardDetail | None:
    """The card page data, or None when the card is unknown."""
    card = cards_repo.get_card(session, card_id)
    if card is None:
        return None
    set_info = cards_repo.get_set_by_code(session, card.set_code) if card.set_code else None
    non_foil_qty, foil_qty = collection.get_quantities(session, card_id, owner=owner)
    owned = bool(non_foil_qty or foil_qty)
    default_id = collection_repo.default_group_id(session, owner=owner)

    groups_owned: list[dict[str, Any]] = []
    binder_picks: list[dict[str, Any]] = []
    if owned:
        default_group = (
            collection_repo.get_group(session, default_id, owner=owner) if default_id else None
        )
        groups_owned.append(
            {
                "group_id": default_id,
                "group_name": default_group.name if default_group else "My Collection",
                "regular": non_foil_qty,
                "foil": foil_qty,
            }
        )
        # Custom binders this owned printing can be hand-picked into (membership only).
        binder_picks = [
            {"id": g_id, "name": g_name, "member": member}
            for g_id, g_name, member in collection_repo.binders_with_membership(
                session, card_id, owner=owner
            )
        ]
    add_groups = [
        {"id": g_id, "name": g_name}
        for g_id, g_name in collection_repo.binder_choices(session, owner=owner)
    ]

    legalities = card.legalities or {}
    legal_formats: list[str] = []
    non_legal_formats: list[tuple[str, str]] = []
    for fmt in FORMAT_ORDER:
        status = legalities.get(fmt)
        if not status:
            continue
        if status == "legal":
            legal_formats.append(fmt)
        else:
            non_legal_formats.append((fmt, status))

    scryfall_uri = (card.related_uris or {}).get("scryfall") or (
        f"https://scryfall.com/cards/{card.set_code}/{card.collector_number}"
    )
    return CardDetail(
        card=card,
        set_info=set_info,
        non_foil_qty=non_foil_qty,
        foil_qty=foil_qty,
        card_faces_data=card.card_faces or None,
        other_printings=_other_printings(session, card, currency, owner=owner),
        groups_owned=groups_owned,
        add_groups=add_groups,
        binder_picks=binder_picks,
        decks_used=_decks_using(session, card.name or "", owner=owner),
        legal_formats=legal_formats,
        non_legal_formats=non_legal_formats,
        prices_strip={
            "eur": price_with_fallback(session, card.name, card.prices, False, "EUR"),
            "eur_foil": price_with_fallback(session, card.name, card.prices, True, "EUR"),
            "usd": price_with_fallback(session, card.name, card.prices, False, "USD"),
        },
        scryfall_uri=scryfall_uri,
    )


def _decks_using(session: Session, card_name: str, *, owner: int | None) -> list[dict[str, Any]]:
    """Decks that list this card name (any printing), with main and side totals."""
    totals: dict[int, dict[str, Any]] = {}
    for deck_id, deck_name, is_sideboard, quantity in collection_repo.deck_usage(
        session, card_name, owner=owner
    ):
        entry = totals.setdefault(deck_id, {"id": deck_id, "name": deck_name, "main": 0, "side": 0})
        entry["side" if is_sideboard else "main"] = quantity
    owned_by_name = collection_repo.owned_by_name(session, card_name, owner=owner)
    total_required = sum(d["main"] + d["side"] for d in totals.values())
    for deck in totals.values():
        required = deck["main"] + deck["side"]
        deck["owned"] = min(required, owned_by_name)
        deck["owned_total"] = owned_by_name
        deck["shares"] = total_required > owned_by_name
    return list(totals.values())


def _other_printings(
    session: Session, card: Card, currency: str, *, owner: int | None
) -> list[dict[str, Any]]:
    """Other printings of the same card name with owned state and price."""
    printings = []
    for other, set_name, released_at in cards_repo.other_printings(
        session, card.name or "", card.id
    ):
        non_foil, foil = collection.get_quantities(session, other.id, owner=owner)
        printings.append(
            {
                "id": other.id,
                "name": other.name,
                "set_code": other.set_code,
                "collector_number": other.collector_number,
                "image_uris": other.image_uris or None,
                "rarity": other.rarity,
                "set_name": set_name,
                "released_at": released_at,
                "owned_total": non_foil + foil,
                "non_foil_qty": non_foil,
                "foil_qty": foil,
                "price": price_with_fallback(session, other.name, other.prices, False, currency),
            }
        )
    return printings


def card_names(session: Session, query: str) -> list[str]:
    """Up to 8 distinct card names starting with the typed text (needs 2 characters)."""
    prefix = normalize_card_name(query) or ""
    if len(prefix) < 2:
        return []
    return cards_repo.card_names_starting_with(session, prefix, AUTOCOMPLETE_LIMIT)


def card_by_name(session: Session, name: str) -> CardPayload | None:
    """Details of the best stored printing of a card name, or None when it is not stored."""
    card = cards_repo.best_printing_by_name(session, normalize_card_name(name) or "")
    if card is None:
        return None
    return CardPayload(
        id=card.id,
        name=card.name,
        mana_cost=card.mana_cost,
        cmc=card.cmc,
        type_line=card.type_line,
        oracle_text=card.oracle_text,
        power=card.power,
        toughness=card.toughness,
        set_code=card.set_code,
        set_name=card.set_name,
        collector_number=card.collector_number,
        rarity=card.rarity,
        artist=card.artist,
        legalities=card.legalities,
        prices=card.prices,
        image_uris=card.image_uris,
        card_faces=card.card_faces,
    )


@dataclass(frozen=True)
class AddSetResult:
    """Outcome of adding a whole set to the pool."""

    success: bool
    message: str
    added: int = 0
    already_present: int = 0


def add_set_to_collection(session: Session, set_code: str, *, owner: int) -> AddSetResult:
    """Add one copy of every card of a set to the pool (idempotent).

    Cards that are not stored locally yet are fetched from Scryfall first. A
    card already in the pool is left alone. Raises ``ScryfallRateLimited``.
    The caller commits.
    """
    card_set = cards_repo.get_set_by_code(session, set_code)
    if card_set is None:
        return AddSetResult(False, f"Set {set_code} not found. Refresh sets first.")
    foil_only = bool(card_set.foil_only)

    if cards_repo.count_cards_in_set(session, set_code) == 0:
        try:
            fetched = catalog_sync.sync_set_cards(set_code)
        except ScryfallRateLimited:
            raise
        except ScryfallError as exc:
            logger.warning("Error fetching cards for set %s: %s", set_code, exc)
            fetched = 0
        if not fetched:
            return AddSetResult(False, f"No cards available for set {set_code} from Scryfall")

    # Reading again after the sync stored them (the sync commits on its own session).
    session.expire_all()
    card_ids = cards_repo.card_ids_in_set(session, set_code)
    added = sum(
        1
        for card_id in card_ids
        if collection.ensure_in_pool(session, card_id, is_foil=foil_only, owner=owner)
    )
    return AddSetResult(
        True,
        f"Added {added} new card(s) to My Collection; {len(card_ids) - added} already present.",
        added=added,
        already_present=len(card_ids) - added,
    )
