"""The deck builder page and the view it is built from (ADR 0009).

``/deck/<id>`` and ``/deck/new`` render a Jinja page with a mount element, the
builder view in a ``deck-builder-data`` JSON block, the page options in
``deck-builder-options``, and the built Svelte bundle. The routes the builder
calls are covered here and in ``test_deck_builder.py``. The component itself is
checked in a browser (``.scratch/interactive-deckbuilder/browser-check/``).
"""

import json
import re
from pathlib import Path

import pytest
from conftest import builder_view, page_json

from magic_collector.schemas.responses import DeckBuilderView


def _builder_data(html):
    return page_json(html, "deck-builder-data")


def _by_name(rows):
    return {r["name"]: r for r in rows}


def test_saved_deck_view_lists_both_zones_with_quantities_prices_and_totals(client, sample_data):
    response = client.get(f"/deck/{sample_data.deck_id}")
    assert response.status_code == 200
    view = _builder_data(response.get_data(as_text=True))

    assert view["id"] == sample_data.deck_id and view["is_new"] is False
    assert view["name"] == "Test Burn" and view["format"] == "standard"
    main = _by_name(view["main"])
    assert set(main) == {"Ember Bolt", "Tide Caller"}
    assert main["Ember Bolt"]["quantity"] == 4
    assert main["Ember Bolt"]["price"] == 0.25 and main["Ember Bolt"]["line_value"] == 1.0
    assert main["Tide Caller"]["line_value"] == 3.0
    assert main["Ember Bolt"]["mana_cost"] == "{R}"
    side = _by_name(view["sideboard"])
    assert side["Steel Guardian"]["quantity"] == 1 and side["Steel Guardian"]["line_value"] == 3.0
    assert (view["main_total"], view["side_total"], view["total_cards"]) == (6, 1, 7)
    assert view["value"] == 7.0 and view["currency_symbol"] == "$"


def test_new_deck_view_is_an_empty_unsaved_deck_and_stores_nothing(client, db):
    response = client.get("/deck/new")
    assert response.status_code == 200
    view = _builder_data(response.get_data(as_text=True))
    assert view["id"] is None and view["is_new"] is True
    assert view["name"] == "Untitled deck"
    assert view["main"] == [] and view["sideboard"] == []
    assert (view["main_total"], view["side_total"], view["total_cards"], view["value"]) == (
        0,
        0,
        0,
        0,
    )
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0


def test_the_view_uses_the_display_currency(client, sample_data):
    client.set_cookie("currency", "EUR")
    view = _builder_data(client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True))
    assert view["currency_symbol"] == "€"
    assert _by_name(view["main"])["Ember Bolt"]["price"] == 0.20


@pytest.mark.parametrize("path", ["/deck/{id}", "/deck/new"])
def test_the_page_data_is_exactly_the_response_model(client, sample_data, path):
    # frontend/deck-builder/src/lib/api.ts mirrors DeckBuilderView; the block must match it.
    html = client.get(path.format(id=sample_data.deck_id)).get_data(as_text=True)
    data = _builder_data(html)
    assert DeckBuilderView.model_validate(data).model_dump() == data


def test_an_unknown_deck_is_404(client):
    assert client.get("/deck/999999").status_code == 404


@pytest.mark.parametrize("path", ["/deck/{id}/builder", "/deck/new/builder"])
def test_the_temporary_builder_routes_are_gone(client, sample_data, path):
    # Until cut-over (ticket 08) the Svelte builder had its own routes.
    assert client.get(path.format(id=sample_data.deck_id)).status_code == 404


def test_the_deck_pages_load_no_old_page_script(client, sample_data):
    for path in (f"/deck/{sample_data.deck_id}", "/deck/new"):
        html = client.get(path).get_data(as_text=True)
        assert "/static/js/pages/" not in html


# --- The rest of the view: rows' ownership, groups, right column, header (ticket 07) --------


def _short_deck(seed, sample_data):
    """Ember Bolt 4 main + 2 side (4 owned), Tide Caller 2 (2 owned), an unknown card."""
    return seed.deck(
        "Short",
        main=[("Ember Bolt", 4), ("Tide Caller", 2), ("Nowhere Card", 1)],
        sideboard=[("Ember Bolt", 2)],
    )


def test_rows_say_how_many_you_own_and_whether_that_is_enough(client, seed, sample_data):
    view = builder_view(client, _short_deck(seed, sample_data))
    main = _by_name(view["main"])
    # Ember Bolt: 6 copies across both zones, 4 owned, so not owned in either zone.
    assert (main["Ember Bolt"]["own"], main["Ember Bolt"]["status"]) == (4, "partial")
    assert _by_name(view["sideboard"])["Ember Bolt"]["status"] == "partial"
    assert (main["Tide Caller"]["own"], main["Tide Caller"]["status"]) == (2, "owned")
    assert main["Nowhere Card"]["status"] == "not_found"


def test_the_ownership_block_counts_copies_and_names_short_and_unknown_cards(
    client, seed, sample_data
):
    view = builder_view(client, _short_deck(seed, sample_data))
    own = view["ownership"]
    assert (own["owned_copies"], own["total_copies"]) == (6, 9)
    assert round(own["pct"], 1) == 66.7
    assert own["short"] == ["Ember Bolt"] and own["not_found"] == ["Nowhere Card"]
    assert view["checks"] == [
        "9 cards · 3 unique",
        "Colors: U · R",
        "1 card short in your collection",
        "1 card not found",
    ]


def test_a_deck_you_fully_own_says_so(client, sample_data):
    view = builder_view(client, sample_data.deck_id)
    assert view["ownership"]["short"] == [] and view["ownership"]["not_found"] == []
    assert view["ownership"]["pct"] == 100
    assert view["checks"][-1] == "All cards owned"


def test_the_view_groups_each_zone_for_every_mode(client, sample_data):
    groups = builder_view(client, sample_data.deck_id)["groups"]
    assert set(groups) == {"type", "color", "cmc", "name"}
    assert groups["type"]["main"] == [
        {"title": "Creatures", "names": ["Tide Caller"]},
        {"title": "Instants", "names": ["Ember Bolt"]},
    ]
    assert groups["type"]["sideboard"] == [{"title": "Artifacts", "names": ["Steel Guardian"]}]
    assert [g["title"] for g in groups["color"]["main"]] == ["Blue", "Red"]
    assert [g["title"] for g in groups["cmc"]["main"]] == ["Mana value 1", "Mana value 2"]
    assert groups["name"]["main"] == [
        {"title": "E", "names": ["Ember Bolt"]},
        {"title": "T", "names": ["Tide Caller"]},
    ]


def test_the_view_has_the_curve_preview_colours_and_header(client, seed, sample_data, db):
    db.execute(
        "UPDATE cards SET image_uris = ? WHERE name = 'Ember Bolt'",
        ('{"normal": "https://cards.scryfall.io/normal/front/e/b/ember.jpg"}',),
    )
    db.execute("UPDATE decks SET description = 'Burn them' WHERE id = ?", (sample_data.deck_id,))
    db.commit()
    view = builder_view(client, sample_data.deck_id)
    assert view["curve"] == [
        {"label": "1", "count": 4, "pct": 100},
        {"label": "2", "count": 2, "pct": 50},
    ]
    assert view["preview"] == "https://cards.scryfall.io/normal/front/e/b/ember.jpg"
    assert view["colors"] == ["U", "R"]
    assert view["description"] == "Burn them"
    assert view["cover"] is None


def test_a_cover_from_a_card_carries_the_artist_credit(client, seed, db):
    seed.set("art")
    card = seed.card("Painted Drake", set_code="art", artist="Rebecca Guay")
    art = f"https://cards.scryfall.io/art_crop/front/0/a/{card}.jpg?1700000000"
    deck_id = seed.deck("Covered", main=[("Painted Drake", 1)])
    db.execute(
        "UPDATE decks SET image_url = ?, image_card_id = ? WHERE id = ?", (art, card, deck_id)
    )
    db.commit()
    assert builder_view(client, deck_id)["cover"] == {
        "url": art,
        "is_full_card": False,
        "credit": "Illustrated by Rebecca Guay · © Wizards of the Coast",
        "card_name": "Painted Drake",
    }


def test_each_row_has_its_cards_image_for_the_preview(client, sample_data, db):
    # Owner request after ticket 07: the preview shows the card of the hovered row.
    normal = "https://cards.scryfall.io/normal/front/0/a/0a1b2c3d-0000-4000-8000-00000000000a.jpg"
    art = "https://cards.scryfall.io/art_crop/front/0/a/0a1b2c3d-0000-4000-8000-00000000000b.jpg"
    db.execute(
        "UPDATE cards SET image_uris = ? WHERE name = 'Tide Caller'",
        (json.dumps({"normal": normal}),),
    )
    # A double-faced card has its images on the faces.
    db.execute(
        "UPDATE cards SET image_uris = '{}', card_faces = ? WHERE name = 'Steel Guardian'",
        (json.dumps([{"image_uris": {"normal": normal}}, {"image_uris": {}}]),),
    )
    # Only an art crop: never shown as the preview, which carries no artist credit (C9).
    db.execute(
        "UPDATE cards SET image_uris = ? WHERE name = 'Ember Bolt'",
        (json.dumps({"art_crop": art}),),
    )
    db.commit()
    view = builder_view(client, sample_data.deck_id)
    main = _by_name(view["main"])
    assert main["Tide Caller"]["image"] == normal
    assert _by_name(view["sideboard"])["Steel Guardian"]["image"] == normal
    assert main["Ember Bolt"]["image"] is None  # the preview keeps the deck's own


def test_the_view_has_the_formats_warnings(client, seed):
    seed.card("Bad Card", legalities={"standard": "banned"})
    deck_id = seed.deck("Banned", main=[("Bad Card", 4)], format="standard")
    warnings = builder_view(client, deck_id)["warnings"]
    assert any("Bad Card" in w and "banned" in w.lower() for w in warnings)


def test_a_draft_view_has_ownership_groups_and_warnings_too(client, seed, sample_data):
    seed.card("Bad Card", legalities={"standard": "banned"})
    answer = client.post(
        "/api/deck/draft_view",
        json={"format": "standard", "cards": [{"name": "Bad Card", "quantity": 2}]},
    ).get_json()
    view = answer["view"]
    assert view["main"][0]["status"] == "missing"
    assert view["ownership"]["short"] == ["Bad Card"]
    assert view["groups"]["type"]["main"] == [{"title": "Cards", "names": ["Bad Card"]}]
    assert any("Bad Card" in w for w in view["warnings"])
    assert view["cover"] is None and view["preview"] is None


def _options(html):
    return page_json(html, "deck-builder-options")


def test_the_page_options_have_the_formats_group_modes_and_missing_cards(client, seed, sample_data):
    seed.card("Old Card", legalities={"modern": "legal"})
    html = client.get(f"/deck/{sample_data.deck_id}?group=cmc&missing=Foo|Bar").get_data(
        as_text=True
    )
    options = _options(html)
    assert options["group"] == "cmc"
    assert options["group_modes"] == [
        {"value": "type", "label": "Type"},
        {"value": "color", "label": "Color"},
        {"value": "cmc", "label": "Mana value"},
        {"value": "name", "label": "Card name"},
    ]
    assert options["missing_cards"] == ["Foo", "Bar"]
    # The stored formats, plus the deck's own format when no card has it (as the Edit dialog).
    assert options["formats"] == [
        {"value": "modern", "label": "Modern"},
        {"value": "standard", "label": "standard"},
    ]


def test_an_unknown_group_mode_falls_back_to_type(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}?group=zzz").get_data(as_text=True)
    assert _options(html)["group"] == "type"


def test_the_new_deck_page_has_options_too(client, sample_data):
    options = _options(client.get("/deck/new").get_data(as_text=True))
    assert options["group"] == "type" and options["missing_cards"] == []


# --- Deck actions answer with the view, so the page updates in place (ticket 07) ----------


def test_editing_the_header_answers_with_the_updated_view(client, sample_data):
    response = client.post(
        "/update_deck",
        data={
            "deck_id": sample_data.deck_id,
            "name": "Hot Burn",
            "description": "Fast",
            "format": "modern",
        },
    )
    assert response.status_code == 200
    view = response.get_json()["view"]
    assert (view["name"], view["description"], view["format"]) == ("Hot Burn", "Fast", "modern")
    assert view["main_total"] == 6  # the cards are kept
    assert DeckBuilderView.model_validate(view).model_dump() == view


def test_a_pasted_list_replaces_the_cards_and_answers_with_the_view(client, sample_data, scryfall):
    response = client.post(
        "/update_deck",
        data={
            "deck_id": sample_data.deck_id,
            "name": "Test Burn",
            "format": "standard",
            "main_deck_text": "// Main deck\n3 Tide Caller (XYZ) 17\n1 Nowhere Card",
            "sideboard_text": "2 Ember Bolt",
        },
    )
    answer = response.get_json()
    assert answer["missing_cards"] == ["Nowhere Card"]
    view = answer["view"]
    assert [(r["name"], r["quantity"]) for r in view["main"]] == [("Tide Caller", 3)]
    assert [(r["name"], r["quantity"]) for r in view["sideboard"]] == [("Ember Bolt", 2)]


def test_emptying_a_deck_answers_with_the_empty_view(client, sample_data):
    response = client.post(f"/deck/{sample_data.deck_id}/clear")
    assert response.status_code == 200
    view = response.get_json()["view"]
    assert view["main"] == [] and view["sideboard"] == [] and view["name"] == "Test Burn"


def test_a_pasted_list_replaces_a_drafts_lines(client, sample_data):
    response = client.post(
        "/api/deck/draft_view",
        json={
            "cards": [{"name": "Steel Guardian", "quantity": 2}],
            "paste": {
                "main_deck_text": "// Main deck\n4 Ember Bolt (TST) 1\n1 Nowhere Card",
                "sideboard_text": "2 Tide Caller",
            },
        },
    )
    assert response.status_code == 200
    answer = response.get_json()
    assert answer["cards"] == [
        {"name": "Ember Bolt", "quantity": 4, "is_sideboard": False},
        {"name": "Nowhere Card", "quantity": 1, "is_sideboard": False},
        {"name": "Tide Caller", "quantity": 2, "is_sideboard": True},
    ]
    # Unknown names stay until Save, which reports them; the view says "not found".
    assert answer["view"]["ownership"]["not_found"] == ["Nowhere Card"]


def test_a_draft_cannot_take_a_paste_and_a_change_at_once(client, sample_data):
    response = client.post(
        "/api/deck/draft_view",
        json={
            "paste": {"main_deck_text": "1 Ember Bolt"},
            "change": {"name": "Ember Bolt", "quantity": 1},
        },
    )
    assert response.status_code == 400


def test_pasting_into_another_users_deck_is_404_and_changes_nothing(client, seed, sample_data, db):
    client.login_as(seed.user("intruder"))
    response = client.post(
        "/update_deck",
        data={"deck_id": sample_data.deck_id, "name": "Mine", "main_deck_text": "1 Tide Caller"},
    )
    assert response.status_code == 404 and "view" not in response.get_json()
    rows = db.execute(
        "SELECT card_name, quantity FROM deck_cards WHERE deck_id = ? ORDER BY card_name",
        (sample_data.deck_id,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("Ember Bolt", 4),
        ("Steel Guardian", 1),
        ("Tide Caller", 2),
    ]


@pytest.mark.parametrize(
    "main",
    [
        "100001 Ember Bolt",  # past the quantity limit
        "60000 Ember Bolt\n60000 Ember Bolt",  # two lines that merge past it
        "\n".join(f"1 Card {i}" for i in range(2001)),  # past the row limit (MAX_DECK_ROWS)
    ],
)
def test_a_pasted_draft_keeps_to_the_limits(client, sample_data, main):
    response = client.post("/api/deck/draft_view", json={"paste": {"main_deck_text": main}})
    assert response.status_code == 400 and response.get_json()["success"] is False


def test_a_pasted_list_keeps_the_cover(client, seed, db):
    seed.set("art")
    card = seed.card("Painted Drake", set_code="art", id="0a1b2c3d-0000-4000-8000-000000000001")
    art = f"https://cards.scryfall.io/art_crop/front/0/a/{card}.jpg"
    deck_id = seed.deck("Covered", main=[("Painted Drake", 1)])
    db.execute(
        "UPDATE decks SET image_url = ?, image_card_id = ? WHERE id = ?", (art, card, deck_id)
    )
    db.commit()
    # The builder sends the header fields with the list, the cover URL among them.
    client.post(
        "/update_deck",
        data={
            "deck_id": deck_id,
            "name": "Covered",
            "image_url": art,
            "main_deck_text": "2 Painted Drake",
        },
    )
    row = db.execute(
        "SELECT image_url, image_card_id FROM decks WHERE id = ?", (deck_id,)
    ).fetchone()
    assert tuple(row) == (art, card)


# --- The bundle (ADR 0009, sections 3 and 7) ------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "src" / "magic_collector" / "static" / "build"
SOURCES = ROOT / "frontend" / "deck-builder" / "src"


def test_the_page_loads_the_committed_bundle_into_the_mount_element(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert 'id="deckBuilderRoot"' in html
    assert re.search(r'<link rel="stylesheet" href="/static/build/deck-builder\.css\?v=\d+">', html)
    assert re.search(r'<script defer src="/static/build/deck-builder\.js\?v=\d+"></script>', html)
    # Committed, so a clone with `uv sync` and no Node still has the builder.
    assert (BUILD / "deck-builder.js").stat().st_size > 0
    assert (BUILD / "deck-builder.css").stat().st_size > 0


def test_the_bundle_stylesheet_has_no_data_urls():
    # font-src and style-src allow only this site; no imported asset may be inlined.
    assert "data:" not in (BUILD / "deck-builder.css").read_text()


def test_components_use_no_style_attribute_and_no_raw_html():
    # A style attribute is blocked by the CSP; {@html} is the Svelte form of |safe.
    offenders = []
    for path in SOURCES.rglob("*.svelte"):
        text = path.read_text()
        if re.search(r"\sstyle\s*=", text) or "{@html" in text:
            offenders.append(path.name)
    assert offenders == []


# --- Editing a saved deck: the card-row answer carries the new view (ticket 05) -------------


def test_a_card_change_answers_with_the_updated_view(client, sample_data):
    response = client.post(
        f"/deck/{sample_data.deck_id}/cards", json={"name": "Ember Bolt", "quantity": 2}
    )
    assert response.status_code == 200
    view = response.get_json()["view"]
    assert _by_name(view["main"])["Ember Bolt"]["quantity"] == 2
    assert _by_name(view["main"])["Ember Bolt"]["line_value"] == 0.5
    assert (view["main_total"], view["side_total"], view["total_cards"]) == (4, 1, 5)
    assert view["value"] == 6.5
    assert DeckBuilderView.model_validate(view).model_dump() == view


def test_a_move_answers_with_the_card_in_its_new_zone_only(client, sample_data):
    response = client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={"name": "Steel Guardian", "quantity": 1, "is_sideboard": False, "move": True},
    )
    view = response.get_json()["view"]
    assert "Steel Guardian" in _by_name(view["main"]) and view["sideboard"] == []
    assert (view["main_total"], view["side_total"]) == (7, 0)


# --- Editing a new deck: the draft view (ticket 05) -----------------------------------------

DRAFT = {
    "name": "My draft",
    "format": "standard",
    "cards": [
        {"name": "Ember Bolt", "quantity": 4},
        {"name": "Steel Guardian", "quantity": 1, "is_sideboard": True},
    ],
}


def _draft(client, **change):
    body = {**DRAFT, "change": change} if change else DRAFT
    return client.post("/api/deck/draft_view", json=body)


def test_the_draft_view_shows_the_lines_with_prices_and_stores_nothing(client, sample_data, db):
    response = _draft(client)
    assert response.status_code == 200
    answer = response.get_json()
    view = answer["view"]
    assert view["id"] is None and view["is_new"] is True
    assert view["name"] == "My draft" and view["format"] == "standard"
    assert _by_name(view["main"])["Ember Bolt"]["line_value"] == 1.0
    assert _by_name(view["sideboard"])["Steel Guardian"]["price"] == 3.0
    assert (view["main_total"], view["side_total"], view["value"]) == (4, 1, 4.0)
    assert answer["cards"] == [
        {"name": "Ember Bolt", "quantity": 4, "is_sideboard": False},
        {"name": "Steel Guardian", "quantity": 1, "is_sideboard": True},
    ]
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 1  # only sample_data's


def test_a_draft_change_sets_a_quantity(client, sample_data):
    answer = _draft(client, name="Ember Bolt", quantity=2).get_json()
    assert answer["cards"][0] == {"name": "Ember Bolt", "quantity": 2, "is_sideboard": False}
    assert answer["view"]["main_total"] == 2 and answer["view"]["value"] == 3.5


def test_a_draft_change_to_zero_removes_the_line(client, sample_data):
    answer = _draft(client, name="Ember Bolt", quantity=0).get_json()
    assert [c["name"] for c in answer["cards"]] == ["Steel Guardian"]
    assert answer["view"]["main"] == []


def test_a_draft_move_sets_the_destination_and_drops_the_source(client, sample_data):
    answer = _draft(client, name="Steel Guardian", quantity=1, is_sideboard=False, move=True)
    view = answer.get_json()["view"]
    assert set(_by_name(view["main"])) == {"Ember Bolt", "Steel Guardian"}
    assert view["sideboard"] == []


def test_a_card_the_catalog_does_not_know_stays_without_a_price(client, sample_data):
    body = {**DRAFT, "cards": [{"name": "Nowhere Card", "quantity": 2}]}
    view = client.post("/api/deck/draft_view", json=body).get_json()["view"]
    assert view["main"][0]["name"] == "Nowhere Card" and view["main"][0]["price"] is None
    assert view["value"] == 0


def test_a_malformed_draft_is_refused_with_a_field_error(client):
    response = client.post("/api/deck/draft_view", json={"cards": [{"quantity": "many"}]})
    assert response.status_code in (400, 422)
    assert response.get_json()["success"] is False


def test_the_draft_view_needs_the_csrf_token(raw_client):
    response = raw_client.post("/api/deck/draft_view", json=DRAFT)
    assert response.status_code == 400 and response.get_json()["success"] is False


def test_the_draft_view_needs_a_login(anon_client):
    response = anon_client.post("/api/deck/draft_view", json=DRAFT)
    assert response.status_code == 401


def test_saving_a_draft_answers_with_the_stored_decks_view(client, sample_data):
    response = client.post(
        "/api/deck/save_draft",
        json={"name": "Saved draft", "cards": DRAFT["cards"]},
    )
    answer = response.get_json()
    view = answer["view"]
    assert view["id"] == answer["deck_id"] and view["is_new"] is False
    assert view["name"] == "Saved draft"
    assert (view["main_total"], view["side_total"], view["value"]) == (4, 1, 4.0)


# --- Adding from the search: one copy more (ticket 06, checklist 3.4 decision) ----------------


def _ember_rows(db, deck_id):
    return db.execute(
        "SELECT quantity, is_sideboard FROM deck_cards WHERE deck_id = ? AND card_name = 'Ember Bolt'",
        (deck_id,),
    ).fetchall()


def test_adding_a_card_already_in_the_deck_adds_one_copy(client, sample_data, db):
    response = client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={"name": "Ember Bolt", "quantity": 1, "add": True},
    )
    view = response.get_json()["view"]
    assert _by_name(view["main"])["Ember Bolt"]["quantity"] == 5
    assert view["main_total"] == 7
    assert [tuple(r) for r in _ember_rows(db, sample_data.deck_id)] == [(5, 0)]


def test_adding_stops_at_the_quantity_limit(client, sample_data, db):
    client.post(
        f"/deck/{sample_data.deck_id}/cards", json={"name": "Ember Bolt", "quantity": 100_000}
    )
    client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={"name": "Ember Bolt", "quantity": 5, "add": True},
    )
    assert [tuple(r) for r in _ember_rows(db, sample_data.deck_id)] == [(100_000, 0)]


def test_adding_to_a_draft_stops_at_the_quantity_limit(client, sample_data):
    response = client.post(
        "/api/deck/draft_view",
        json={
            "cards": [{"name": "Ember Bolt", "quantity": 100_000}],
            "change": {"name": "Ember Bolt", "quantity": 5, "add": True},
        },
    )
    assert response.get_json()["cards"][0]["quantity"] == 100_000


def test_adding_a_card_to_the_other_zone_starts_a_row_there(client, sample_data):
    response = client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={"name": "Steel Guardian", "quantity": 1, "is_sideboard": False, "add": True},
    )
    view = response.get_json()["view"]
    assert _by_name(view["main"])["Steel Guardian"]["quantity"] == 1
    assert _by_name(view["sideboard"])["Steel Guardian"]["quantity"] == 1


def test_adding_to_a_draft_adds_one_copy(client, sample_data):
    answer = _draft(client, name="Ember Bolt", quantity=1, add=True).get_json()
    assert answer["cards"][0] == {"name": "Ember Bolt", "quantity": 5, "is_sideboard": False}


@pytest.mark.parametrize(
    "change",
    [
        {"name": "Ember Bolt", "quantity": 0, "add": True},
        {"name": "Ember Bolt", "quantity": 1, "add": True, "move": True},
    ],
)
def test_an_add_needs_copies_and_cannot_be_a_move(client, sample_data, db, change):
    response = client.post(f"/deck/{sample_data.deck_id}/cards", json=change)
    assert response.status_code == 400 and response.get_json()["success"] is False
    assert [tuple(r) for r in _ember_rows(db, sample_data.deck_id)] == [(4, 0)]


@pytest.mark.parametrize("path", ["/deck/{id}", "/deck/new"])
def test_the_page_has_the_shared_advanced_search_form_in_a_modal(client, sample_data, path):
    html = client.get(path.format(id=sample_data.deck_id)).get_data(as_text=True)
    assert 'id="deckAdvancedSearchModal"' in html
    assert re.search(
        r'<form[^>]+action="/api/deck_advanced_search"[^>]+id="deckAdvancedForm"', html
    )
    assert 'id="deckAdvancedResults"' in html  # the results component mounts here
    assert 'value="tst"' in html and 'value="xyz"' in html  # the set picker lists the sets


# --- A card of the deck as its cover (the ★ row button) -------------------------------------


def _cover_row(db, deck_id):
    return tuple(
        db.execute("SELECT image_url, image_card_id FROM decks WHERE id = ?", (deck_id,)).fetchone()
    )


def test_a_card_of_the_deck_becomes_its_cover_with_the_artist_credit(client, seed, db):
    seed.set("art")
    art = "https://cards.scryfall.io/art_crop/front/0/a/drake.jpg"
    card = seed.card(
        "Painted Drake",
        set_code="art",
        artist="Rebecca Guay",
        image_uris={
            "art_crop": art,
            "normal": "https://cards.scryfall.io/normal/front/0/a/drake.jpg",
        },
    )
    deck_id = seed.deck("Covered", main=[("Painted Drake", 2)])
    response = client.post(f"/deck/{deck_id}/cover", json={"name": "Painted Drake"})
    assert response.status_code == 200 and response.get_json()["success"] is True
    # The art crop, as the tile picker stores it, and the card it came from (C9 credit).
    assert _cover_row(db, deck_id) == (art, card)
    cover = response.get_json()["view"]["cover"]
    assert cover == {
        "url": art,
        "is_full_card": False,
        "credit": "Illustrated by Rebecca Guay · © Wizards of the Coast",
        "card_name": "Painted Drake",
    }
    assert builder_view(client, deck_id)["cover"] == cover


def test_a_sideboard_card_can_be_the_cover_too(client, sample_data, db):
    art = "https://cards.scryfall.io/art_crop/front/0/a/steel.jpg"
    db.execute(
        "UPDATE cards SET image_uris = ? WHERE name = 'Steel Guardian'",
        (json.dumps({"art_crop": art}),),
    )
    db.commit()
    response = client.post(f"/deck/{sample_data.deck_id}/cover", json={"name": "Steel Guardian"})
    assert response.status_code == 200
    assert _cover_row(db, sample_data.deck_id)[0] == art


def test_a_cover_not_from_a_card_has_no_card_name(client, sample_data, db):
    art = "https://cards.scryfall.io/large/front/0/a/other.jpg"
    db.execute("UPDATE decks SET image_url = ? WHERE id = ?", (art, sample_data.deck_id))
    db.commit()
    assert builder_view(client, sample_data.deck_id)["cover"]["card_name"] is None


@pytest.mark.parametrize(
    "name, message",
    [
        ("Painted Drake", "Painted Drake is not in this deck"),  # known, but not in the deck
        ("Ghost Card", "Ghost Card has no card image to use as the cover"),  # in the deck, unknown
        ("Tide Caller", "Tide Caller has no card image to use as the cover"),  # known, no image
    ],
)
def test_only_a_card_of_the_deck_with_an_image_can_be_the_cover(
    client, seed, sample_data, db, name, message
):
    seed.card(
        "Painted Drake",
        collector_number="9",
        image_uris={"art_crop": "https://cards.scryfall.io/art_crop/front/0/a/d.jpg"},
    )
    deck_id = seed.deck("Mixed", main=[("Tide Caller", 1), ("Ghost Card", 1)])
    response = client.post(f"/deck/{deck_id}/cover", json={"name": name})
    assert response.status_code == 400
    assert response.get_json() == {"success": False, "message": message}
    assert _cover_row(db, deck_id) == (None, None)


def test_the_cover_of_an_unknown_deck_is_404(client):
    assert client.post("/deck/999999/cover", json={"name": "Ember Bolt"}).status_code == 404


def test_a_cover_request_without_a_name_is_refused(client, sample_data):
    response = client.post(f"/deck/{sample_data.deck_id}/cover", json={"name": "  "})
    assert response.status_code == 400
    assert [e["field"] for e in response.get_json()["errors"]] == ["name"]


def test_the_cover_card_is_the_default_preview(client, sample_data, db):
    # Owner request: once a card is the cover, the preview shows it when no row is hovered.
    tide = "https://cards.scryfall.io/normal/front/0/a/tide.jpg"
    ember = "https://cards.scryfall.io/normal/front/0/a/ember.jpg"
    db.execute(
        "UPDATE cards SET image_uris = ? WHERE name = 'Tide Caller'",
        (json.dumps({"normal": tide, "art_crop": tide.replace("normal", "art_crop")}),),
    )
    db.execute(
        "UPDATE cards SET image_uris = ? WHERE name = 'Ember Bolt'",
        (json.dumps({"normal": ember}),),
    )
    db.commit()
    # Ember Bolt has the most copies (4 to 2), so it is the preview until Tide Caller is the cover.
    assert builder_view(client, sample_data.deck_id)["preview"] == ember
    answer = client.post(f"/deck/{sample_data.deck_id}/cover", json={"name": "Tide Caller"})
    assert answer.get_json()["view"]["preview"] == tide
    assert builder_view(client, sample_data.deck_id)["preview"] == tide
