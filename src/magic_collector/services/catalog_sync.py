"""Catalog sync: the one place a Scryfall card is written to the ``cards`` table.

Used by the web app (set sync, single-card refresh, deck imports) and by the
bulk loader, so every ingest path shares the same column mapping, name
normalization, history writes and 24 h price rule.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pydantic

from magic_collector import db
from magic_collector.domain.card_names import normalize_card_faces, normalize_card_name
from magic_collector.domain.pricing import is_price_fresh, utc_now_iso
from magic_collector.integrations import scryfall
from magic_collector.integrations.scryfall import ScryfallError, ScryfallRateLimited
from magic_collector.repositories.history import (
    save_card_keywords,
    save_legalities_history,
    save_prices_history,
)
from magic_collector.schemas.scryfall import ScryfallCard, ScryfallSet

logger = logging.getLogger(__name__)

COLLECTION_BATCH = 75  # Scryfall's /cards/collection limit


def prices_to_store(cursor, card_id, new_prices_json):
    """Apply the 24 h rule to one card being written to ``cards``.

    Returns ``(prices_json, prices_updated_at, kept)``. A card refreshed less
    than 24 h ago keeps its stored prices and timestamp (``kept`` is True);
    otherwise the new prices are used and stamped now.
    """
    row = cursor.execute(
        "SELECT prices, prices_updated_at FROM cards WHERE id = ?", (card_id,)
    ).fetchone()
    if row and is_price_fresh(row[1]):
        return row[0], row[1], True
    return new_prices_json, utc_now_iso(), False


_COLUMNS = (
    "id",
    "name",
    "mana_cost",
    "cmc",
    "type_line",
    "oracle_text",
    "power",
    "toughness",
    "colors",
    "color_identity",
    "legalities",
    "games",
    "reserved",
    "foil",
    "nonfoil",
    "finishes",
    "oversized",
    "promo",
    "reprint",
    "variation",
    "set_id",
    "set_code",
    "set_name",
    "collector_number",
    "rarity",
    "artist",
    "border_color",
    "frame",
    "full_art",
    "textless",
    "booster",
    "story_spotlight",
    "edhrec_rank",
    "penny_rank",
    "prices",
    "related_uris",
    "purchase_uris",
    "image_uris",
    "card_faces",
    "prices_updated_at",
)
_UPSERT_SQL = "INSERT OR REPLACE INTO cards ({}) VALUES ({})".format(  # noqa: S608 - fixed column names
    ", ".join(_COLUMNS), ", ".join("?" * len(_COLUMNS))
)


def upsert_card(cursor, card_data, set_code=None):
    """Insert or replace one Scryfall card and append its history rows.

    ``set_code`` overrides the card's own ``set`` field. A card whose prices
    were refreshed less than 24 h ago keeps its stored prices (and no prices
    history row is written). Returns True when the stored prices were kept.
    """
    card_id = card_data.get("id")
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
        card_faces = json.dumps(faces)
    else:
        card_faces = ""

    prices, prices_updated_at, prices_kept = prices_to_store(
        cursor, card_id, json.dumps(card_data.get("prices", {}))
    )

    cursor.execute(
        _UPSERT_SQL,
        (
            card_id,
            card_name,
            mana_cost,
            card_data.get("cmc"),
            type_line,
            oracle_text,
            card_data.get("power"),
            card_data.get("toughness"),
            json.dumps(card_data.get("colors", [])),
            json.dumps(card_data.get("color_identity", [])),
            json.dumps(card_data.get("legalities", {})),
            json.dumps(card_data.get("games", [])),
            card_data.get("reserved", False),
            card_data.get("foil", False),
            card_data.get("nonfoil", False),
            json.dumps(card_data.get("finishes", [])),
            card_data.get("oversized", False),
            card_data.get("promo", False),
            card_data.get("reprint", False),
            card_data.get("variation", False),
            card_data.get("set_id"),
            set_code or card_data.get("set"),
            card_data.get("set_name"),
            card_data.get("collector_number"),
            card_data.get("rarity"),
            card_data.get("artist"),
            card_data.get("border_color"),
            card_data.get("frame"),
            card_data.get("full_art", False),
            card_data.get("textless", False),
            card_data.get("booster", False),
            card_data.get("story_spotlight", False),
            card_data.get("edhrec_rank"),
            card_data.get("penny_rank"),
            prices,
            json.dumps(card_data.get("related_uris", {})),
            json.dumps(card_data.get("purchase_uris", {})),
            json.dumps(card_data.get("image_uris", {})),
            card_faces,
            prices_updated_at,
        ),
    )

    if card_id:
        save_legalities_history(cursor, card_id, card_data.get("legalities", {}))
        save_card_keywords(cursor, card_id, card_data.get("keywords", []))
        if not prices_kept:
            save_prices_history(cursor, card_id, card_data.get("prices", {}))
    return prices_kept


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
_BOOLEAN_SET_COLUMNS = {"digital", "foil_only", "nonfoil_only"}
_UPSERT_SET_SQL = "INSERT OR REPLACE INTO sets ({}) VALUES ({})".format(  # noqa: S608 - fixed column names
    ", ".join(_SET_COLUMNS), ", ".join("?" * len(_SET_COLUMNS))
)


def store_sets(sets: list[ScryfallSet]) -> int:
    """Write sets to the ``sets`` table; returns how many were stored."""
    conn = db.get_raw_connection()
    try:
        cursor = conn.cursor()
        for item in sets:
            record = item.as_record()
            cursor.execute(
                _UPSERT_SET_SQL,
                tuple(
                    record.get(col, False) if col in _BOOLEAN_SET_COLUMNS else record.get(col)
                    for col in _SET_COLUMNS
                ),
            )
        conn.commit()
    finally:
        conn.close()
    return len(sets)


def store_cards(
    cards: list[ScryfallCard],
    set_code: str | None = None,
    *,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[int, int]:
    """Write cards through :func:`upsert_card`; returns ``(stored, failed)``.

    A card that cannot be written is counted and skipped, so one bad row does
    not stop a bulk load.
    """
    conn = db.get_raw_connection()
    stored = failed = 0
    try:
        cursor = conn.cursor()
        for card in cards:
            try:
                upsert_card(cursor, card.as_record(), set_code)
            except Exception:
                logger.exception("Could not store card %s", card.name)
                failed += 1
                continue
            stored += 1
            if on_progress and stored % 1000 == 0:
                on_progress(stored)
        conn.commit()
    finally:
        conn.close()
    return stored, failed


def store_card(card: ScryfallCard | dict[str, Any]) -> bool:
    """Write one card; True when its fresh prices were kept (24 h rule)."""
    record = card.as_record() if isinstance(card, ScryfallCard) else card
    conn = db.get_raw_connection()
    try:
        kept = upsert_card(conn.cursor(), record)
        conn.commit()
    finally:
        conn.close()
    return kept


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
        except Exception as exc:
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
