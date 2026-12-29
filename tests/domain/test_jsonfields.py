from magic_collector.domain.jsonfields import parse_json_or_none


def test_parse_json_or_none():
    assert parse_json_or_none('["R"]') == ["R"]
    assert parse_json_or_none("") is None
    assert parse_json_or_none(None) is None
    assert parse_json_or_none("not json") is None
