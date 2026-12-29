"""Sort orders for collection and binder card lists."""

import re
from collections.abc import Sequence
from typing import Any

from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.domain.mana import COLOR_SYMBOLS
from magic_collector.domain.views import CardView

RARITY_ORDER = {"common": 0, "uncommon": 1, "rare": 2, "mythic": 3}


def collector_key(card: CardView | dict[str, Any]) -> tuple[int, str]:
    """Sort key by collector number (numeric when possible, then raw string)."""
    num = card["collector_number"] or ""
    m = re.match(r"(\d+)", num)
    return (int(m.group(1)) if m else 0, num)


def sort_binder_cards(cards: Sequence[CardView], mode: str) -> list[CardView]:
    """Sort card dicts by collector_number (default), color, rarity, or price."""
    if mode == "price":
        return sorted(cards, key=lambda c: c["line_total"] or 0, reverse=True)
    if mode == "color":

        def color_key(c: CardView) -> tuple[int, int, tuple[int, str]]:
            colors = parse_json_or_none(c["colors"]) or []
            base = collector_key(c)
            if len(colors) == 1:
                return (0, COLOR_SYMBOLS.get(colors[0], 99), base)
            if len(colors) > 1:
                return (1, 0, base)
            return (2, 0, base)

        return sorted(cards, key=color_key)
    if mode == "rarity":
        return sorted(
            cards, key=lambda c: (RARITY_ORDER.get(c["rarity"] or "", 9), collector_key(c))
        )
    return sorted(cards, key=collector_key)
