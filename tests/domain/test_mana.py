import json

from magic_collector.domain.mana import parse_mana_cost, split_mana_cost, symbol_code


def test_single_colour():
    assert parse_mana_cost("{2}{R}{R}") == (0, 1, ["R"], 0, "Red")


def test_multicolour_lists_colours_in_sorted_order():
    assert parse_mana_cost("{G}{W}") == (1, 2, ["G", "W"], 0, "Green + White")


def test_colourless_uses_numeric_value():
    assert parse_mana_cost("{3}") == (2, 0, [], 3, "3")


def test_no_cost_without_colours_is_colourless():
    assert parse_mana_cost("") == (2, 0, [], 0, "Colorless")
    assert parse_mana_cost(None, None) == (2, 0, [], 0, "Colorless")


def test_no_cost_falls_back_to_a_single_colour_from_the_colours_column():
    assert parse_mana_cost("", json.dumps(["U"])) == (0, 1, ["U"], 0, "Blue")


def test_no_cost_with_bad_colours_column_is_colourless():
    assert parse_mana_cost("", "not json")[0] == 2
    assert parse_mana_cost("", json.dumps(["X"]))[0] == 2


def test_split_mana_cost_keeps_text_and_symbols_in_order():
    assert split_mana_cost("{W}{U} or {2}") == [
        ("symbol", "W"),
        ("symbol", "U"),
        ("text", " or "),
        ("symbol", "2"),
    ]
    assert split_mana_cost(None) == []


def test_symbol_code_joins_hybrid_symbols():
    assert symbol_code("W/U") == "WU"
    assert symbol_code("2") == "2"
