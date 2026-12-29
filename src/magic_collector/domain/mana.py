"""Mana and colour rules: colour order, mana-cost parsing and mana-symbol splitting."""

import re

from magic_collector.domain.search_text import MANA_SYMBOL_RE

COLOR_SYMBOLS = {"W": 0, "U": 1, "B": 2, "R": 3, "G": 4}
COLOR_NAMES = ["White", "Blue", "Black", "Red", "Green"]
COLOR_ORDER = "WUBRG"
COLOR_NAME_BY_LETTER = dict(zip(COLOR_ORDER, COLOR_NAMES, strict=True))
VALID_COLOR_CODES = tuple(COLOR_ORDER) + ("C",)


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
