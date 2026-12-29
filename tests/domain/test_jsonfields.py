from magic_collector.domain.jsonfields import parse_optional


def test_parse_optional():
    assert parse_optional('["R"]') == ["R"]
    assert parse_optional("") is None
    assert parse_optional(None) is None
    assert parse_optional("not json") is None
