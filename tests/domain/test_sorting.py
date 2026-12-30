import json

from magic_collector.domain.sorting import (
    breakdown_columns,
    collector_key,
    next_breakdown_sort,
    parse_breakdown_sort,
    sort_binder_cards,
    sort_breakdown_rows,
)


def _binder_card(name, number, rarity="common", colors=None, total=0):
    return {
        "name": name,
        "collector_number": number,
        "rarity": rarity,
        "colors": json.dumps(colors) if colors is not None else None,
        "line_total": total,
    }


def _names(cards):
    return [c["name"] for c in cards]


def test_collector_key_is_numeric_then_raw():
    assert collector_key({"collector_number": "12"}) == (12, "12")
    assert collector_key({"collector_number": None}) == (0, "")


def test_binder_default_sort_is_by_collector_number():
    cards = [_binder_card("b", "10"), _binder_card("a", "9")]
    assert _names(sort_binder_cards(cards, "collector_number")) == ["a", "b"]


def test_binder_sort_by_price_is_descending():
    cards = [_binder_card("cheap", "1", total=1), _binder_card("dear", "2", total=9)]
    assert _names(sort_binder_cards(cards, "price")) == ["dear", "cheap"]


def test_binder_sort_by_rarity():
    cards = [_binder_card("r", "1", "rare"), _binder_card("c", "2", "common")]
    assert _names(sort_binder_cards(cards, "rarity")) == ["c", "r"]


def test_binder_sort_by_colour_orders_wubrg_then_multi_then_colourless():
    cards = [
        _binder_card("none", "1", colors=[]),
        _binder_card("multi", "2", colors=["W", "U"]),
        _binder_card("green", "3", colors=["G"]),
        _binder_card("white", "4", colors=["W"]),
    ]
    assert _names(sort_binder_cards(cards, "color")) == ["white", "green", "multi", "none"]


# --- Collection "By" table ---------------------------------------------------------


def test_breakdown_columns_never_include_the_icon_column():
    assert breakdown_columns("set") == ("name", "released", "owned", "value")
    for perspective in ("rarity", "type", "color"):
        assert breakdown_columns(perspective) == ("name", "cards", "value")


def test_parse_breakdown_sort_accepts_only_the_perspectives_columns():
    assert parse_breakdown_sort("value", "desc", "rarity") == ("value", "desc")
    assert parse_breakdown_sort("released", "asc", "set") == ("released", "asc")
    assert parse_breakdown_sort("released", "asc", "color") == (None, "asc")
    assert parse_breakdown_sort("value", "sideways", "set") == (None, "asc")
    assert parse_breakdown_sort(None, None, "set") == (None, "asc")


def test_header_cycle_is_ascending_descending_cleared():
    assert next_breakdown_sort("value", None, "asc") == ("value", "asc")
    assert next_breakdown_sort("value", "value", "asc") == ("value", "desc")
    assert next_breakdown_sort("value", "value", "desc") == (None, None)
    # Another column starts ascending.
    assert next_breakdown_sort("name", "value", "desc") == ("name", "asc")


def _row(name, value=0.0, unique=0, total=0, released=None, owned=0, count=0):
    return {
        "name": name,
        "value": value,
        "unique": unique,
        "total": total,
        "released_at": released,
        "owned_unique": owned,
        "card_count": count,
    }


def test_sort_breakdown_rows_by_each_column():
    a = _row("alpha", value=3.0, unique=1, total=9, released="2021-01-01", owned=5, count=10)
    b = _row("Bravo", value=1.0, unique=2, total=2, released="2019-06-01", owned=1, count=100)
    c = _row("charlie", value=2.0, unique=2, total=5, released="2023-03-03", owned=3, count=3)
    rows = [a, b, c]

    def names(column, direction):
        return [r["name"] for r in sort_breakdown_rows(rows, column, direction)]

    assert names("name", "asc") == ["alpha", "Bravo", "charlie"]  # case-insensitive
    assert names("name", "desc") == ["charlie", "Bravo", "alpha"]
    assert names("value", "asc") == ["Bravo", "charlie", "alpha"]
    assert names("value", "desc") == ["alpha", "charlie", "Bravo"]
    assert names("released", "asc") == ["Bravo", "alpha", "charlie"]
    assert names("cards", "asc") == ["alpha", "Bravo", "charlie"]  # unique, then copies
    assert names("owned", "desc") == ["charlie", "alpha", "Bravo"]  # share of the set
    assert names(None, "asc") == ["alpha", "Bravo", "charlie"]  # default order kept


def test_sort_breakdown_rows_keeps_the_default_order_for_ties():
    rows = [_row("first", value=1.0), _row("second", value=1.0), _row("third", value=2.0)]
    asc = [r["name"] for r in sort_breakdown_rows(rows, "value", "asc")]
    desc = [r["name"] for r in sort_breakdown_rows(rows, "value", "desc")]
    assert asc == ["first", "second", "third"]
    assert desc == ["third", "first", "second"]
