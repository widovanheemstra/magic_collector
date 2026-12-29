"""Catalog sync: the one place a Scryfall card is written to the ``cards`` table.

Used by the web app (set sync, single-card refresh, deck imports) and by the
bulk loader, so every ingest path shares the same column mapping, name
normalization, history writes and 24 h price rule.
"""

import json

from magic_collector.domain.card_names import normalize_card_faces, normalize_card_name
from magic_collector.domain.pricing import is_price_fresh, utc_now_iso
from magic_collector.repositories.history import (
    save_card_keywords,
    save_legalities_history,
    save_prices_history,
)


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
_UPSERT_SQL = "INSERT OR REPLACE INTO cards ({}) VALUES ({})".format(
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
