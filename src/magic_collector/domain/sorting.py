"""Sort orders for collection and binder card lists."""

import re
from collections.abc import Sequence
from typing import Any

from magic_collector.domain.jsonfields import parse_optional
from magic_collector.domain.mana import COLOR_SYMBOLS, parse_mana_cost

RARITY_ORDER = {"common": 0, "uncommon": 1, "rare": 2, "mythic": 3}


def collector_number_key(collector: str | None) -> tuple[str, int]:
    """Sort key for a collector number: prefix first, then its number.

    "A-115" -> ("A", 115), "CH1" -> ("CH", 1), "304" -> ("", 304); a number
    that is not numeric sorts by its raw text.
    """
    collector = collector or ""
    prefix_match = re.match(r"^([A-Za-z]+)-?", collector)
    if prefix_match:
        prefix = prefix_match.group(1)
        rest = collector[len(prefix) :].lstrip("-")
        try:
            num = int(rest) if rest else 0
        except ValueError:
            num = 0
        return (prefix, num)
    try:
        return ("", int(collector) if collector else 0)
    except ValueError:
        return (collector, 0)


def sort_collection(collection: Sequence[Any], sort_mode: str = "collector_number") -> list[Any]:
    """Sort collection cards by the given mode.

    Each card entry is a tuple: (card_data..., quantity, is_foil, added_at, updated_at, price, line_total)
    card_data columns: id(0), name(1), mana_cost(2), cmc(3), type_line(4), oracle_text(5),
      power(6), toughness(7), colors(8), color_identity(9), legalities(10), games(11),
      reserved(12), foil(13), nonfoil(14), finishes(15), oversized(16), promo(17),
      reprint(18), variation(19), set_id(20), set_code(21), set_name(22),
      collector_number(23), rarity(24), artist(25), border_color(26), frame(27),
      full_art(28), textless(29), booster(30), story_spotlight(31), prices(32),
      related_uris(33), purchase_uris(34), image_uris(35), card_faces(36)
    """

    def sort_key(card: Any) -> tuple[Any, ...]:
        card_data = card[:37]
        mana_cost = card_data[2]
        rarity = RARITY_ORDER.get(card_data[24], 99) if card_data[24] else 99
        number_key = collector_number_key(card_data[23])

        if sort_mode == "color":
            colors_col = card_data[8]
            cat, color_count, _colors, _numeric, display = parse_mana_cost(mana_cost, colors_col)
            # category -> color_count -> display_name -> rarity -> collector_number
            return (cat, color_count, display, rarity, number_key, card_data[0])
        if sort_mode == "rarity":
            return (rarity, number_key, card_data[0])
        return (number_key, rarity, card_data[0])

    return sorted(collection, key=sort_key)


def collector_key(card: dict[str, Any]) -> tuple[int, str]:
    """Sort key by collector number (numeric when possible, then raw string)."""
    num = card["collector_number"] or ""
    m = re.match(r"(\d+)", num)
    return (int(m.group(1)) if m else 0, num)


def sort_binder_cards(cards: Sequence[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    """Sort card dicts by collector_number (default), color, rarity, or price."""
    if mode == "price":
        return sorted(cards, key=lambda c: c["line_total"] or 0, reverse=True)
    if mode == "color":

        def color_key(c: dict[str, Any]) -> tuple[int, int, tuple[int, str]]:
            colors = parse_optional(c["colors"]) or []
            base = collector_key(c)
            if len(colors) == 1:
                return (0, COLOR_SYMBOLS.get(colors[0], 99), base)
            if len(colors) > 1:
                return (1, 0, base)
            return (2, 0, base)

        return sorted(cards, key=color_key)
    if mode == "rarity":
        return sorted(cards, key=lambda c: (RARITY_ORDER.get(c["rarity"], 9), collector_key(c)))
    return sorted(cards, key=collector_key)
