import json
from datetime import UTC, datetime, timedelta

from magic_collector.domain.pricing import (
    is_price_fresh,
    line_total,
    next_refresh_at,
    price_from_json,
    price_from_twins,
    price_key,
    resolve_card_price,
)

PRICES = json.dumps({"usd": "1.50", "usd_foil": "4.00", "eur": "1.20", "eur_foil": None})


def test_price_from_json_picks_currency_and_finish():
    assert price_from_json(PRICES) == 1.5
    assert price_from_json(PRICES, is_foil=True) == 4.0
    assert price_from_json(PRICES, currency="EUR") == 1.2


def test_foil_price_falls_back_to_non_foil():
    assert price_from_json(PRICES, is_foil=True, currency="EUR") == 1.2


def test_price_from_json_returns_none_for_missing_or_bad_data():
    assert price_from_json(None) is None
    assert price_from_json("") is None
    assert price_from_json("not json") is None
    assert price_from_json(json.dumps({"usd": None})) is None
    assert price_from_json(json.dumps([1, 2])) is None


def test_resolve_card_price_prefers_own_price():
    twin = json.dumps({"usd": "9.00"})
    assert resolve_card_price(PRICES, twin) == 1.5


def test_resolve_card_price_falls_back_to_twin():
    twin = json.dumps({"usd": "9.00"})
    assert resolve_card_price(json.dumps({"usd": None}), twin) == 9.0
    assert resolve_card_price(None, None) is None


def test_price_from_twins_skips_the_cards_own_row():
    own = json.dumps({"usd": None})
    twin = json.dumps({"usd": "2.00"})
    assert price_from_twins(own, [own, twin]) == 2.0
    assert price_from_twins(own, [own]) is None
    assert price_from_twins(own, []) is None


def test_price_freshness_window():
    now = datetime.now(UTC)
    assert is_price_fresh((now - timedelta(hours=1)).isoformat())
    assert not is_price_fresh((now - timedelta(hours=25)).isoformat())
    assert not is_price_fresh(None)
    assert not is_price_fresh("garbage")


def test_next_refresh_is_24h_after_the_oldest_timestamp():
    old = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    newer = old + timedelta(hours=3)
    assert next_refresh_at([newer.isoformat(), old.isoformat(), None]) == old + timedelta(hours=24)
    assert next_refresh_at([None]) is None


def test_line_total_values_both_finishes_and_ignores_missing_prices():
    assert line_total(2.0, 3, 5.0, 1) == 11.0
    assert line_total(None, 3, 5.0, 2) == 10.0
    assert line_total(None, 3, None, 2) == 0


def test_price_key_maps_eur_and_defaults_to_usd():
    assert price_key("EUR") == "eur"
    assert price_key("USD") == "usd"
    assert price_key("GBP") == "usd"
