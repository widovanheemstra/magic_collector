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


# --- Collection "By" table -----------------------------------------------------------

SORT_DIRECTIONS = ("asc", "desc")


def _owned_share(row: dict[str, Any]) -> tuple[float, int]:
    count = row.get("card_count") or 0
    owned = row.get("owned_unique") or 0
    return (owned / count if count else 1.0, owned)


_BREAKDOWN_KEYS: dict[str, Any] = {
    "name": lambda row: str(row.get("name") or "").lower(),
    "released": lambda row: str(row.get("released_at") or ""),
    "owned": _owned_share,
    "cards": lambda row: (row.get("unique") or 0, row.get("total") or 0),
    "value": lambda row: row.get("value") or 0.0,
}


def breakdown_columns(perspective: str) -> tuple[str, ...]:
    """The sortable columns of the "By" table in a perspective (never the icon column).

    Args:
        perspective: One of the perspectives in ``domain.perspectives``.

    Returns:
        Column keys: name, released, owned and value for sets; name, cards and
        value otherwise.
    """
    if perspective == "set":
        return ("name", "released", "owned", "value")
    return ("name", "cards", "value")


def parse_breakdown_sort(
    sort: str | None, direction: str | None, perspective: str
) -> tuple[str | None, str]:
    """The sort a request asks for, or none (the default order) when it is not valid.

    Args:
        sort: The ``?sort=`` column.
        direction: The ``?dir=`` direction, ``asc`` or ``desc``.
        perspective: The current perspective; only its columns are valid.

    Returns:
        ``(column, direction)``, or ``(None, "asc")`` for the default order.
    """
    if sort in breakdown_columns(perspective) and direction in SORT_DIRECTIONS:
        return sort, direction
    return None, "asc"


def next_breakdown_sort(
    column: str, current: str | None, direction: str
) -> tuple[str | None, str | None]:
    """The sort a column header leads to: ascending, then descending, then cleared.

    Args:
        column: The header's column.
        current: The column sorted on now, or None for the default order.
        direction: The current direction.

    Returns:
        ``(column, direction)`` for the header link, or ``(None, None)`` to clear.
    """
    if current != column:
        return column, "asc"
    if direction == "asc":
        return column, "desc"
    return None, None


def sort_breakdown_rows(
    rows: Sequence[dict[str, Any]], column: str | None, direction: str
) -> list[dict[str, Any]]:
    """Rows sorted on a column; with no column the given (default) order is kept.

    Equal values keep their default order in both directions.

    Args:
        rows: The rows in the perspective's default order.
        column: A column of :func:`breakdown_columns`, or None.
        direction: ``asc`` or ``desc``.

    Returns:
        The sorted rows.
    """
    if column not in _BREAKDOWN_KEYS:
        return list(rows)
    # sorted() is stable also with reverse=True, so ties keep the default order.
    return sorted(rows, key=_BREAKDOWN_KEYS[column], reverse=direction == "desc")
