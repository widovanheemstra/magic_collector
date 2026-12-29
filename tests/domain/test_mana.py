from magic_collector.domain.mana import split_mana_cost, symbol_code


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
