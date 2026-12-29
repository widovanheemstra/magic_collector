"""Catalog sync: the one place a Scryfall card is written to the ``cards`` table.

Used by the web app (set sync, single-card refresh, deck imports) and by the
bulk loader, so every ingest path shares the same column mapping, name
normalization, history writes and 24 h price rule.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pydantic
from sqlalchemy.orm import Session

from magic_collector import db
from magic_collector.domain.card_names import normalize_card_faces, normalize_card_name
from magic_collector.domain.pricing import is_price_fresh, utc_now_iso
from magic_collector.integrations import scryfall
from magic_collector.integrations.scryfall import ScryfallError, ScryfallRateLimited
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories.history import (
    save_card_keywords,
    save_legalities_history,
    save_prices_history,
)
from magic_collector.schemas.scryfall import ScryfallCard, ScryfallSet

logger = logging.getLogger(__name__)

COLLECTION_BATCH = 75  # Scryfall's /cards/collection limit


def prices_to_store(
    session: Session, card_id: str | None, new_prices: Any
) -> tuple[Any, str, bool]:
    """Apply the 24 h rule to one card being written to ``cards``.

    Returns ``(prices, prices_updated_at, kept)``. A card refreshed less than
    24 h ago keeps its stored prices and timestamp (``kept`` is True);
    otherwise the new prices are used and stamped now.
    """
    stored = cards_repo.stored_prices(session, card_id) if card_id else None
    if stored and is_price_fresh(stored[1]):
        return stored[0], stored[1] or "", True
    return new_prices, utc_now_iso(), False


def upsert_card(session: Session, card_data: dict[str, Any], set_code: str | None = None) -> bool:
    """Insert or update one Scryfall card and append its history rows. The caller commits.

    ``set_code`` overrides the card's own ``set`` field. A card whose prices
    were refreshed less than 24 h ago keeps its stored prices (and no prices
    history row is written). Returns True when the stored prices were kept.
    """
    card_id = card_data["id"]
    card_name = normalize_card_name(card_data.get("name", ""))
    oracle_text = card_data.get("oracle_text", "")
    mana_cost = card_data.get("mana_cost", "")
    type_line = card_data.get("type_line", "")

    faces = card_data.get("card_faces", [])
    if faces:
        faces = normalize_card_faces(faces)
        front, back = faces[0], faces[1]
        card_name = front.get("name", "") + " // " + back.get("name", "")
        oracle_text = front.get("oracle_text", "") + " \n//\n " + back.get("oracle_text", "")
        mana_cost = front.get("mana_cost", "") + "  // " + back.get("mana_cost", "")
        type_line = front.get("type_line", "") + " // " + back.get("type_line", "")

    prices, prices_updated_at, prices_kept = prices_to_store(
        session, card_id, card_data.get("prices", {})
    )

    cards_repo.save_card(
        session,
        {
            "id": card_id,
            "name": card_name,
            "mana_cost": mana_cost,
            "cmc": card_data.get("cmc"),
            "type_line": type_line,
            "oracle_text": oracle_text,
            "power": card_data.get("power"),
            "toughness": card_data.get("toughness"),
            "colors": card_data.get("colors", []),
            "color_identity": card_data.get("color_identity", []),
            "legalities": card_data.get("legalities", {}),
            "games": card_data.get("games", []),
            "reserved": card_data.get("reserved", False),
            "foil": card_data.get("foil", False),
            "nonfoil": card_data.get("nonfoil", False),
            "finishes": card_data.get("finishes", []),
            "oversized": card_data.get("oversized", False),
            "promo": card_data.get("promo", False),
            "reprint": card_data.get("reprint", False),
            "variation": card_data.get("variation", False),
            "set_id": card_data.get("set_id"),
            "set_code": set_code or card_data.get("set"),
            "set_name": card_data.get("set_name"),
            "collector_number": card_data.get("collector_number"),
            "rarity": card_data.get("rarity"),
            "artist": card_data.get("artist"),
            "border_color": card_data.get("border_color"),
            "frame": card_data.get("frame"),
            "full_art": card_data.get("full_art", False),
            "textless": card_data.get("textless", False),
            "booster": card_data.get("booster", False),
            "story_spotlight": card_data.get("story_spotlight", False),
            "edhrec_rank": card_data.get("edhrec_rank"),
            "penny_rank": card_data.get("penny_rank"),
            "prices": prices,
            "related_uris": card_data.get("related_uris", {}),
            "purchase_uris": card_data.get("purchase_uris", {}),
            "image_uris": card_data.get("image_uris", {}),
            "card_faces": faces or None,
            "prices_updated_at": prices_updated_at,
        },
    )
    save_legalities_history(session, card_id, card_data.get("legalities", {}))
    save_card_keywords(session, card_id, card_data.get("keywords", []))
    if not prices_kept:
        save_prices_history(session, card_id, card_data.get("prices", {}))
    return prices_kept


_BOOLEAN_SET_COLUMNS = {"digital", "foil_only", "nonfoil_only"}
_SET_COLUMNS = (
    "id",
    "code",
    "name",
    "set_type",
    "released_at",
    "block_code",
    "block",
    "parent_set_code",
    "card_count",
    "digital",
    "foil_only",
    "nonfoil_only",
    "scryfall_uri",
    "uri",
    "icon_svg_uri",
    "search_uri",
    "printed_size",
)


def store_sets(sets: list[ScryfallSet]) -> int:
    """Write sets to the ``sets`` table; returns how many were stored."""
    with db.unit_of_work() as session:
        for item in sets:
            record = item.as_record()
            cards_repo.save_set(
                session,
                {
                    col: record.get(col, False) if col in _BOOLEAN_SET_COLUMNS else record.get(col)
                    for col in _SET_COLUMNS
                },
            )
    return len(sets)


_CHUNK = 500  # cards written per transaction


def store_cards(
    cards: list[ScryfallCard],
    set_code: str | None = None,
    *,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[int, int]:
    """Write cards through :func:`upsert_card`; returns ``(stored, failed)``.

    Cards are committed in chunks. A card that cannot be written is counted
    and skipped, so one bad row does not stop a bulk load.
    """
    stored = failed = 0
    for start in range(0, len(cards), _CHUNK):
        chunk = cards[start : start + _CHUNK]
        try:
            with db.unit_of_work() as session:
                for card in chunk:
                    upsert_card(session, card.as_record(), set_code)
                session.flush()
            chunk_stored, chunk_failed = len(chunk), 0
        except Exception:  # justified: CLI bulk load; the bad card is found and logged below
            # Find the bad card(s): redo the chunk one card at a time.
            chunk_stored = chunk_failed = 0
            for card in chunk:
                try:
                    with db.unit_of_work() as session:
                        upsert_card(session, card.as_record(), set_code)
                    chunk_stored += 1
                except Exception:  # justified: one bad card must not stop a bulk load
                    logger.exception("Could not store card %s", card.name)
                    chunk_failed += 1
        if on_progress and (stored + chunk_stored) // 1000 > stored // 1000:
            on_progress((stored + chunk_stored) // 1000 * 1000)
        stored += chunk_stored
        failed += chunk_failed
    return stored, failed


def store_card(card: ScryfallCard | dict[str, Any]) -> bool:
    """Write one card; True when its fresh prices were kept (24 h rule)."""
    record = card.as_record() if isinstance(card, ScryfallCard) else card
    with db.unit_of_work() as session:
        return upsert_card(session, record)


def sync_sets() -> int:
    """Fetch every set from Scryfall and store it. Raises ``ScryfallError``."""
    return store_sets(scryfall.get_sets())


def sync_set_cards(set_code: str) -> int:
    """Fetch the cards of one set and store them. Returns how many; raises ``ScryfallError``."""
    cards = scryfall.get_set_cards(set_code)
    if cards:
        store_cards(cards, set_code)
    return len(cards)


def fetch_card_record(card_id: str) -> ScryfallCard | None:
    """One card from Scryfall, or None when it is gone or the lookup failed.

    Removed cards (Arena "A-" cards) answer 404; callers fall back gracefully.
    Rate limiting still raises ``ScryfallRateLimited``.
    """
    try:
        return scryfall.get_card(card_id)
    except ScryfallRateLimited:
        raise
    except ScryfallError as exc:
        logger.warning("Error fetching card %s from Scryfall: %s", card_id, exc)
        return None


def refresh_card(card_id: str) -> bool | None:
    """Re-fetch one card. None: Scryfall has no such card; else True when prices were kept."""
    card = fetch_card_record(card_id)
    if card is None:
        return None
    return store_card(card)


def sync_missing_cards(card_names: list[str]) -> list[str]:
    """Fetch cards not yet in the local database by name and store them.

    Returns the names that still could not be found (invalid names or Scryfall
    errors). Raises ``ScryfallRateLimited`` when Scryfall keeps answering 429.
    """
    still_missing: list[str] = []
    for i in range(0, len(card_names), COLLECTION_BATCH):
        batch = [normalize_card_name(name) for name in card_names[i : i + COLLECTION_BATCH]]
        try:
            result = scryfall.get_cards_collection([{"name": name} for name in batch])
            for card in result.data:
                store_card(card)
            still_missing.extend(item["name"] for item in result.not_found if "name" in item)
        except ScryfallRateLimited:
            # Not "card not found": let the route tell the user to try later.
            raise
        except ScryfallError as exc:
            logger.warning("Error syncing cards from Scryfall: %s", exc)
            still_missing.extend(name for name in batch if name)
    return still_missing


@dataclass
class BulkLoadResult:
    sets: int
    cards: int
    failed: int


def load_bulk(
    *, bulk_type: str = "default_cards", on_progress: Callable[[str], None] | None = None
) -> BulkLoadResult:
    """Load every set and every card from Scryfall's bulk file (rule C6).

    Never fetches single cards from the API. Raises ``ScryfallError`` when the
    sets, the bulk list or the file cannot be fetched.
    """
    say = on_progress or (lambda message: None)
    say("Loading sets...")
    set_count = sync_sets()
    say(f"Loaded {set_count} sets. Reading the bulk data list...")
    info = next((item for item in scryfall.get_bulk_data_info() if item.type == bulk_type), None)
    if info is None:
        raise scryfall.ScryfallPayloadError(f"Scryfall offers no '{bulk_type}' bulk file.")
    say(f"Downloading {info.type} (this may take a while)...")
    raw_cards = scryfall.download_bulk_file(info)
    say(f"Downloaded {len(raw_cards)} cards. Storing them...")

    cards: list[ScryfallCard] = []
    invalid = 0
    for raw in raw_cards:
        try:
            cards.append(ScryfallCard.model_validate(raw))
        except pydantic.ValidationError:
            invalid += 1
            logger.warning("Skipping an invalid card in the bulk file: %s", raw.get("id"))
    stored, failed = store_cards(cards, on_progress=lambda n: say(f"  Processed {n} cards..."))
    return BulkLoadResult(sets=set_count, cards=stored, failed=failed + invalid)
