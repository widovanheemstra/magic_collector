import json

from magic_collector.domain.sorting import (
    collector_key,
    sort_binder_cards,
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
