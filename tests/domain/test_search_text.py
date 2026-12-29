from magic_collector.domain.search_text import normalize_search_text


def test_symbols_are_case_and_order_insensitive():
    assert normalize_search_text("{r}") == normalize_search_text("{R}")
    assert normalize_search_text("{W/U}") == normalize_search_text("{U/W}")


def test_whitespace_collapses_and_empty_is_blank():
    assert normalize_search_text("  Deal  3\n damage ") == "deal 3 damage"
    assert normalize_search_text(None) == ""
