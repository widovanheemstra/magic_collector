import json

from magic_collector.domain.sorting import (
    collector_key,
    collector_number_key,
    sort_binder_cards,
    sort_collection,
)


def _entry(card_id, collector, rarity="common", mana_cost="{R}", colors=None):
    row = [None] * 37
    row[0] = card_id
    row[2] = mana_cost
    row[8] = json.dumps(colors) if colors else None
    row[23] = collector
    row[24] = rarity
    return tuple(row) + (1, 0)


def _ids(entries):
    return [e[0] for e in entries]


def test_collector_number_key_handles_prefixes_and_numbers():
    assert collector_number_key("A-115") == ("A", 115)
    assert collector_number_key("CH1") == ("CH", 1)
    assert collector_number_key("304") == ("", 304)
    assert collector_number_key("") == ("", 0)
    assert collector_number_key("12a") == ("12a", 0)
    assert collector_number_key("A-x") == ("A", 0)


def test_sort_collection_by_collector_number_is_numeric():
    cards = [_entry("c", "10"), _entry("a", "2"), _entry("b", "9")]
    assert _ids(sort_collection(cards)) == ["a", "b", "c"]


def test_sort_collection_by_rarity():
    cards = [_entry("m", "1", "mythic"), _entry("c", "2", "common"), _entry("r", "3", "rare")]
    assert _ids(sort_collection(cards, "rarity")) == ["c", "r", "m"]


def test_sort_collection_by_colour_groups_single_multi_then_colourless():
    cards = [
        _entry("less", "1", mana_cost="{3}"),
        _entry("multi", "2", mana_cost="{R}{G}"),
        _entry("red", "3", mana_cost="{R}"),
    ]
    assert _ids(sort_collection(cards, "color")) == ["red", "multi", "less"]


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
