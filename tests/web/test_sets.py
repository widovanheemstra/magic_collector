def test_sets_list_shows_every_seeded_set_newest_first(client, sample_data):
    resp = client.get("/sets")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Test Set" in html
    assert "Other Set" in html
    # Historical list ordered by release date, newest first.
    assert html.index("Other Set") < html.index("Test Set")


def test_set_overview_lists_seeded_cards(client, sample_data):
    resp = client.get("/cards/tst")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Ember Bolt" in html
    assert "Steel Guardian" in html


def test_unknown_set_redirects_to_sets_list(client):
    resp = client.get("/cards/nope")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/sets")


def test_owned_toggle_links_are_query_only_so_the_router_keeps_the_set_path(client, sample_data):
    html = client.get("/cards/tst").get_data(as_text=True)
    # Query-only hrefs: static/js/spa-href.js resolves them against the
    # current page path (/cards/tst), not the origin. Link text identifies
    # each toggle (the Collector sort link also has href="?sort=collector").
    assert 'href="?sort=collector">All</a>' in html
    assert 'href="?sort=collector&owned=1">Owned</a>' in html

    # With owned applied, All drops the flag and Owned keeps it.
    owned_html = client.get("/cards/tst", query_string={"owned": "1"}).get_data(as_text=True)
    assert 'href="?sort=collector">All</a>' in owned_html
    assert 'href="?sort=collector&owned=1">Owned</a>' in owned_html


def test_owned_filter_shows_only_owned_cards(client, seed, sample_data):
    seed.card("Unowned Card", set_code="tst", collector_number="99")

    html_all = client.get("/cards/tst").get_data(as_text=True)
    html_owned = client.get("/cards/tst", query_string={"owned": "1"}).get_data(as_text=True)

    assert "Unowned Card" in html_all
    assert "Ember Bolt" in html_owned
    assert "Unowned Card" not in html_owned


def _rate_limit_scryfall(monkeypatch):
    from magic_collector.integrations import scryfall as scryfall_client

    class Limited:
        status_code = 429
        headers = {}

    monkeypatch.setattr(scryfall_client.requests, "request", lambda *a, **k: Limited())


def test_fetch_sets_reports_scryfall_rate_limit(client, db, monkeypatch):
    _rate_limit_scryfall(monkeypatch)
    resp = client.post("/fetch_sets")
    data = resp.get_json()
    assert resp.status_code == 429
    assert data["success"] is False
    assert "rate limit" in data["message"].lower()
    assert db.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 0


def test_fetch_cards_reports_scryfall_rate_limit(client, db, monkeypatch):
    _rate_limit_scryfall(monkeypatch)
    resp = client.post("/fetch_cards/lea")
    data = resp.get_json()
    assert resp.status_code == 429
    assert data["success"] is False
    assert "rate limit" in data["message"].lower()
    assert db.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 0


def test_refresh_card_reports_scryfall_rate_limit(client, monkeypatch):
    _rate_limit_scryfall(monkeypatch)
    resp = client.post("/refresh_card/some-card-id")
    assert resp.status_code == 429
    body = resp.get_data(as_text=True)
    assert "rate limit" in body.lower()
    assert "Traceback" not in body
