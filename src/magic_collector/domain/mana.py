"""Mana and colour rules: colour order, mana-cost parsing and mana-symbol splitting."""

import json
import re

from magic_collector.domain.search_text import MANA_SYMBOL_RE

COLOR_SYMBOLS = {"W": 0, "U": 1, "B": 2, "R": 3, "G": 4}
COLOR_NAMES = ["White", "Blue", "Black", "Red", "Green"]
COLOR_ORDER = "WUBRG"
VALID_COLOR_CODES = tuple(COLOR_ORDER) + ("C",)


def parse_mana_cost(
    mana_cost: str | None, colors_json: str | None = None
) -> tuple[int, int, list[str], int, str]:
    """Parse a mana cost string and return a sort key tuple.

    Returns (category, color_count, unique_colors, numeric_value, display_name)
    where:
      category: 0=single_color, 1=multi_color, 2=colorless
      color_count: number of unique colors
      unique_colors: sorted list of color symbols
      numeric_value: for colorless cards, the mana cost number
      display_name: human-readable color group name
    """
    if not mana_cost:
        if colors_json:
            try:
                colors_list = json.loads(colors_json)
                if colors_list and len(colors_list) == 1:
                    color = colors_list[0]
                    return (0, 1, [color], 0, COLOR_NAMES[COLOR_SYMBOLS[color]])
            except (json.JSONDecodeError, TypeError, KeyError):
                pass
        return (2, 0, [], 0, "Colorless")

    color_symbols = re.findall(r"([WUBRG])", mana_cost)
    unique_colors = sorted(set(color_symbols))
    color_count = len(unique_colors)

    if color_count == 1:
        color = unique_colors[0]
        return (0, 1, unique_colors, 0, COLOR_NAMES[COLOR_SYMBOLS[color]])
    if color_count >= 2:
        display = " + ".join(COLOR_NAMES[COLOR_SYMBOLS[c]] for c in unique_colors)
        return (1, color_count, unique_colors, 0, display)
    numeric_match = re.search(r"(\d+)", mana_cost)
    numeric_value = int(numeric_match.group(1)) if numeric_match else 0
    return (2, 0, [], numeric_value, str(numeric_value))


def split_mana_cost(mana_cost: str | None) -> list[tuple[str, str]]:
    """Split '{W}{U}{2}' into ('symbol', 'W'), ('symbol', 'U'), ('symbol', '2') parts.

    Text between symbols comes back as ('text', ...) parts, in order.
    """
    if not mana_cost:
        return []
    parts = MANA_SYMBOL_RE.split(mana_cost)
    tokens: list[tuple[str, str]] = []
    for i, part in enumerate(parts):
        if i % 2 == 0:
            if part:
                tokens.append(("text", part))
        else:
            tokens.append(("symbol", part))
    return tokens


def symbol_code(symbol: str) -> str:
    """The file-name code of a mana symbol: hybrid 'W/U' becomes 'WU'."""
    return re.sub(r"[^0-9A-Za-z]", "", symbol)
