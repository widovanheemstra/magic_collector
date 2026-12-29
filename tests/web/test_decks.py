import re


def _format_options(html):
    """Return list of (value, selected, label) tuples from the format select."""
    match = re.search(r'<select[^>]*name="format".*?</select>', html, flags=re.S)
    assert match, "format select not found"
    select = match.group(0)
    options = []
    for tag in re.findall(r"<option\b[^>]*>.*?</option>", select, flags=re.S):
        value = re.search(r'value="([^"]*)"', tag)
        selected = " selected" in tag
        label = re.sub(r"<[^>]+>", "", tag).strip()
        options.append((value.group(1) if value else "", selected, label))
    return options


def _warnings_block(html):
    match = re.search(
        r'<div class="mc-db-block" id="deckWarningsBlock".*?<ul class="mc-db-warnings"[^>]*>(.*?)</ul>',
        html,
        flags=re.S,
    )
    return match.group(1) if match else ""


def test_deck_view_renders_seeded_deck(client, sample_data):
    resp = client.get(f"/deck/{sample_data.deck_id}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Test Burn" in html
    # Every deck card name exists in the cards table, so nothing is missing.
    assert "All cards owned" in html


def test_deck_view_unknown_deck_returns_404(client):
    resp = client.get("/deck/99999")
    assert resp.status_code == 404
    assert "Deck not found" in resp.get_data(as_text=True)


def test_decks_list_shows_seeded_deck(client, sample_data):
    resp = client.get("/decks")
    assert resp.status_code == 200
    assert "Test Burn" in resp.get_data(as_text=True)


def test_format_options_come_from_stored_legality_data(client, seed):
    seed.card(
        "Legal Card",
        legalities={
            "standard": "legal",
            "commander": "legal",
            "pauper": "legal",
        },
    )
    deck_id = seed.deck("Format Deck", main=[("Legal Card", 1)], format="Kitchen Table")

    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    options = _format_options(html)
    values = [value for value, _selected, _label in options]
    assert "standard" in values
    assert "commander" in values
    assert "pauper" in values
    # Existing free-text formats still render and stay selected.
    assert "Kitchen Table" in values
    selected = [value for value, is_selected, _label in options if is_selected]
    assert selected == ["Kitchen Table"]
    # Displayed header format is unchanged.
    meta = re.search(r'<span class="mc-db-meta">(.*?)</span>', html, flags=re.S).group(1)
    assert "Kitchen Table" in meta


def test_format_dropdown_selects_matching_stored_format_case_insensitively(client, seed):
    seed.card("Legal Card", legalities={"standard": "legal", "commander": "legal"})
    deck_id = seed.deck("Format Deck", main=[("Legal Card", 1)], format="Commander")

    options = _format_options(client.get(f"/deck/{deck_id}").get_data(as_text=True))
    selected = [value for value, is_selected, _label in options if is_selected]
    assert len(selected) == 1
    assert selected[0].lower() == "commander"


def test_banned_card_warning_is_shown(client, seed):
    seed.card("Bad Card", legalities={"standard": "banned", "commander": "legal"})
    seed.card("Good Card", legalities={"standard": "legal", "commander": "legal"})
    deck_id = seed.deck(
        "Banned Deck",
        main=[("Bad Card", 4), ("Good Card", 56)],
        format="standard",
    )

    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    warnings = _warnings_block(html)
    assert "Bad Card" in warnings
    assert "banned" in warnings.lower()
    assert "Good Card" not in warnings


def test_card_count_mismatch_warning_for_constructed_format(client, seed):
    seed.card("Legal Card", legalities={"standard": "legal"})
    deck_id = seed.deck("Small Deck", main=[("Legal Card", 12)], format="standard")

    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    warnings = _warnings_block(html)
    assert "60" in warnings
    assert "12" in warnings


def test_commander_count_expectation_is_one_hundred(client, seed):
    seed.card(
        "Blue Leader",
        type_line="Legendary Creature — Wizard",
        color_identity=["U"],
        legalities={"commander": "legal"},
    )
    short_id = seed.deck("Short Commander", main=[("Blue Leader", 1)], format="commander")
    short_html = client.get(f"/deck/{short_id}").get_data(as_text=True)
    assert "100" in _warnings_block(short_html)

    full_id = seed.deck("Full Commander", main=[("Blue Leader", 100)], format="commander")
    full_html = client.get(f"/deck/{full_id}").get_data(as_text=True)
    assert "100" not in _warnings_block(full_html)


def test_brawl_count_expectation_is_exactly_sixty(client, seed):
    seed.card(
        "Brawl Card",
        type_line="Legendary Creature — Wizard",
        color_identity=["U"],
        legalities={"brawl": "legal"},
    )
    deck_id = seed.deck("Big Brawl", main=[("Brawl Card", 61)], format="brawl")
    warnings = _warnings_block(client.get(f"/deck/{deck_id}").get_data(as_text=True))
    assert "60" in warnings


def test_commander_color_identity_violation_warning(client, seed):
    seed.card(
        "Blue Leader",
        type_line="Legendary Creature — Wizard",
        color_identity=["U"],
        legalities={"commander": "legal"},
    )
    seed.card(
        "Island Hopper",
        type_line="Creature",
        color_identity=["U"],
        legalities={"commander": "legal"},
    )
    seed.card(
        "Red Rebel", type_line="Creature", color_identity=["R"], legalities={"commander": "legal"}
    )
    deck_id = seed.deck(
        "Identity Deck",
        main=[("Blue Leader", 48), ("Island Hopper", 51), ("Red Rebel", 1)],
        format="commander",
    )

    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    warnings = _warnings_block(html)
    assert "Red Rebel" in warnings
    assert "color identity" in warnings.lower()
    assert "Island Hopper" not in warnings
    # Count is legal (100 cards), so no count warning is present.
    assert "100 cards" not in warnings


def test_warnings_api_previews_format_without_saving(client, seed, db):
    seed.card(
        "Red Rebel", type_line="Creature", color_identity=["R"], legalities={"commander": "banned"}
    )
    deck_id = seed.deck("Preview Deck", main=[("Red Rebel", 1)], format="standard")

    resp = client.get(f"/api/deck/{deck_id}/warnings", query_string={"format": "commander"})
    assert resp.status_code == 200
    warnings = resp.get_json()["warnings"]
    assert any("Red Rebel" in w and "banned" in w.lower() for w in warnings)
    assert any("100" in w for w in warnings)
    # Previewing must not persist the format.
    row = db.execute("SELECT format FROM decks WHERE id = ?", (deck_id,)).fetchone()
    assert row["format"] == "standard"


def test_warnings_are_non_blocking_for_saving(client, seed, db):
    seed.card("Bad Card", legalities={"standard": "banned"})
    deck_id = seed.deck("Banned Deck", main=[("Bad Card", 1)], format="standard")
    resp = client.post(
        "/update_deck",
        data={
            "deck_id": str(deck_id),
            "name": "Banned Deck Renamed",
            "description": "",
            "format": "standard",
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True
    row = db.execute("SELECT name, format FROM decks WHERE id = ?", (deck_id,)).fetchone()
    assert row["name"] == "Banned Deck Renamed"
    assert row["format"] == "standard"


def test_deck_pages_still_show_format(client, sample_data):
    list_html = client.get("/decks").get_data(as_text=True)
    assert "standard ·" in list_html
    detail_html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    meta = re.search(r'<span class="mc-db-meta">(.*?)</span>', detail_html, flags=re.S).group(1)
    assert "standard" in meta


def test_deck_title_is_click_to_edit_and_rename_endpoint_saves(client, seed, db):
    deck_id = seed.deck("Untitled deck", main=[], format="")
    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    assert 'id="deckTitle"' in html
    assert 'role="button"' in html
    assert "/rename" in html

    resp = client.post(f"/api/deck/{deck_id}/rename", json={"name": "  Mono Red Burn  "})
    assert resp.status_code == 200
    assert resp.get_json() == {"success": True, "name": "Mono Red Burn"}
    row = db.execute("SELECT name FROM decks WHERE id = ?", (deck_id,)).fetchone()
    assert row["name"] == "Mono Red Burn"
    assert "Mono Red Burn" in client.get(f"/deck/{deck_id}").get_data(as_text=True)

    blank = client.post(f"/api/deck/{deck_id}/rename", json={"name": "   "})
    assert blank.status_code == 400
    assert blank.get_json()["success"] is False
    assert (
        db.execute("SELECT name FROM decks WHERE id = ?", (deck_id,)).fetchone()["name"]
        == "Mono Red Burn"
    )

    missing = client.post("/api/deck/99999/rename", json={"name": "Nope"})
    assert missing.status_code == 404


def test_deck_builder_embeds_advanced_search_ui(client, seed, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert 'id="openDeckAdvancedSearch"' in html
    assert "Advanced search" in html
    assert 'id="deckAdvancedForm"' in html
    for field in (
        'name="card_name"',
        'name="text"',
        'name="type"',
        'name="abilities"',
        'name="colors"',
        'name="rarity"',
        'name="cmc"',
        'name="price_min"',
        'name="price_max"',
        'name="set"',
    ):
        assert field in html
    assert "/api/deck_advanced_search" in html


def test_deck_advanced_search_api_filters_and_returns_addable_cards(client, seed, sample_data):
    resp = client.get("/api/deck_advanced_search", query_string={"type": "Creature"})
    assert resp.status_code == 200
    data = resp.get_json()
    names = [r["name"] for r in data["results"]]
    assert "Tide Caller" in names
    assert "Steel Guardian" in names
    assert "Ember Bolt" not in names
    for result in data["results"]:
        assert set(result) >= {"name", "mana_cost", "type_line", "own", "price", "image"}

    red = client.get(
        "/api/deck_advanced_search",
        query_string={
            "colors": "R",
            "rarity": "common",
            "owned": "1",
        },
    ).get_json()
    assert [r["name"] for r in red["results"]] == ["Ember Bolt"]
    assert red["results"][0]["own"] == 4

    # The endpoint must not mutate the deck.
    assert client.get(f"/deck/{sample_data.deck_id}").status_code == 200


def test_deck_advanced_search_api_returns_card_text_type_and_abilities(client, seed):
    seed.card(
        "Sky Scout",
        type_line="Creature — Bird Scout",
        oracle_text="Flying\nWhen Sky Scout enters, draw a card.",
        mana_cost="{1}{U}",
        keywords=["Flying"],
    )
    data = client.get("/api/deck_advanced_search", query_string={"type": "Bird"}).get_json()
    assert len(data["results"]) == 1
    card = data["results"][0]
    assert card["name"] == "Sky Scout"
    assert card["type_line"] == "Creature — Bird Scout"
    assert "Flying" in card["oracle_text"]
    assert card["abilities"] == ["Flying"]


def test_deck_advanced_search_results_render_as_larger_tiles(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert 'class="mc-adv-results" id="deckAdvancedResults"' in html
    assert "mc-adv-card-img" in html
    assert "mc-adv-card-text" in html
    assert "mc-adv-card-abilities" in html


def test_deck_advanced_search_uses_the_reusable_component(client, seed, sample_data):
    seed.set("zzz", "Unused Set")
    seed.card("Unused Card", set_code="zzz", collector_number="1")
    seed.quantity(sample_data.card_ids["ember"], 1)
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    form = re.search(r'<form[^>]*id="deckAdvancedForm".*?</form>', html, flags=re.S).group(0)
    # Same widget parts as /search: overlay set picker with tags, owned toggle, reset.
    assert "data-advanced-search" in form
    assert "mc-set-tags" in form and "data-set-tags" in form
    assert "data-set-filter" in form
    assert "data-set-option" in form
    assert 'data-set-owned="1"' in form and 'data-set-owned="0"' in form
    assert "data-search-reset" in form
    assert '<script src="/static/js/advanced-search.js"></script>' in html
    assert "mc-set-options-static" not in html


def test_deck_new_is_an_unsaved_template_not_in_database(client, seed, db):
    seed.card("Ember Bolt", set_code="tst")
    resp = client.get("/deck/new")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Untitled deck" in html
    assert 'id="saveDeckBtn"' in html
    assert "Not saved" in html
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0


def test_save_draft_endpoint_persists_new_deck_and_cards(client, seed, db):
    seed.card("Ember Bolt", set_code="tst")
    seed.card("Tide Caller", set_code="tst")
    resp = client.post(
        "/api/deck/save_draft",
        json={
            "name": "Fresh Burn",
            "description": "From template",
            "format": "standard",
            "cards": [
                {"name": "Ember Bolt", "quantity": 4, "is_sideboard": False},
                {"name": "Tide Caller", "quantity": 2, "is_sideboard": True},
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    deck_id = data["deck_id"]
    deck = db.execute("SELECT name, format FROM decks WHERE id = ?", (deck_id,)).fetchone()
    assert deck["name"] == "Fresh Burn"
    assert deck["format"] == "standard"
    cards = db.execute(
        "SELECT card_name, quantity, is_sideboard FROM deck_cards WHERE deck_id = ? ORDER BY card_name",
        (deck_id,),
    ).fetchall()
    assert [(r["card_name"], r["quantity"], r["is_sideboard"]) for r in cards] == [
        ("Ember Bolt", 4, 0),
        ("Tide Caller", 2, 1),
    ]


def test_deck_builder_registers_leave_guard_with_save_cancel_neglect(client, sample_data):
    html = client.get("/deck/new").get_data(as_text=True)
    assert "window.mcNavigationGuard" in html
    assert "Save deck" in html
    assert ">Drop</button>" in html
    assert "beforeunload" in html
    assert "mc-leave-modal" in html


def _rate_limit_scryfall(monkeypatch):
    from magic_collector.integrations import scryfall as scryfall_client

    class Limited:
        status_code = 429
        headers = {}

    monkeypatch.setattr(scryfall_client.requests, "request", lambda *a, **k: Limited())


def test_deck_add_card_reports_scryfall_rate_limit_not_missing_card(
    client, sample_data, monkeypatch
):
    _rate_limit_scryfall(monkeypatch)
    resp = client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={
            "name": "Totally New Card",
            "quantity": 1,
            "is_sideboard": False,
        },
    )
    data = resp.get_json()
    assert resp.status_code == 429
    assert data["success"] is False
    assert "rate limit" in data["message"].lower()
    assert "not found" not in data["message"].lower()


def test_pasted_decklist_reports_scryfall_rate_limit_not_missing_card(client, monkeypatch):
    _rate_limit_scryfall(monkeypatch)
    resp = client.post(
        "/update_deck",
        data={
            "name": "Limited Deck",
            "format": "standard",
            "main_deck_text": "4 Totally New Card",
            "sideboard_text": "",
        },
    )
    data = resp.get_json()
    assert data["success"] is False
    assert "rate limit" in data["message"].lower()
    assert "missing_cards" not in data or data["missing_cards"] == []
