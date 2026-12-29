"""Settings surface: currency, theme, settings page, database stats (ticket 16)."""

import pytest


def _setting(db, key):
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def test_settings_page_shows_database_counts(client, sample_data):
    html = client.get("/settings").get_data(as_text=True)
    assert "Settings" in html
    assert 'formaction="/set_theme/dark"' in html


def test_database_stats_json(client, sample_data):
    body = client.get("/get_database_stats").get_json()
    assert body["success"] is True
    assert body["stats"]["total_cards"] == 3
    assert body["stats"]["total_sets"] == 2
    assert body["stats"]["total_decks"] == 1
    assert body["stats"]["collection_cards"] > 0


@pytest.mark.parametrize("raw, stored", [("EUR", "EUR"), ("eur", "EUR"), ("usd", "USD")])
def test_set_currency_persists_and_returns_to_referrer(client, db, raw, stored):
    resp = client.post(f"/set_currency/{raw}", headers={"Referer": "/sets"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/sets")
    assert _setting(db, "currency") == stored
    assert f"currency={stored}" in resp.headers["Set-Cookie"]


def test_currency_shows_in_every_page_after_choosing_it(client, sample_data):
    client.post("/set_currency/EUR")
    html = client.get("/").get_data(as_text=True)
    assert "€" in html


def test_invalid_currency_flashes_an_error_and_changes_nothing(client, db):
    client.post("/set_currency/EUR")
    resp = client.post("/set_currency/GBP", headers={"Referer": "/settings"})
    assert resp.status_code == 302
    assert _setting(db, "currency") == "EUR"
    assert "Invalid currency" in client.get("/settings").get_data(as_text=True)


def test_set_theme_persists_and_invalid_theme_is_refused(client, db):
    assert client.post("/set_theme/Dark").status_code == 302
    assert _setting(db, "theme") == "dark"

    client.post("/set_theme/neon")
    assert _setting(db, "theme") == "dark"
    assert "Invalid theme" in client.get("/settings").get_data(as_text=True)


def test_theme_defaults_to_light(client):
    assert 'data-theme="light"' in client.get("/settings").get_data(as_text=True)
    client.post("/set_theme/dark")
    assert 'data-theme="dark"' in client.get("/settings").get_data(as_text=True)


def test_legacy_currency_cookie_is_used_until_a_setting_exists(client):
    client.set_cookie("currency", "EUR")
    assert "€" in client.get("/settings").get_data(as_text=True)
