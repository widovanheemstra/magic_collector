"""The new (Svelte) deck builder on its own route until cut-over (ADR 0009).

``/deck/<id>/builder`` and ``/deck/new/builder`` render a Jinja page with a
mount element, the builder view in a ``deck-builder-data`` JSON block, and the
built bundle. The old builder on ``/deck/<id>`` is covered by
``test_deck_builder.py``. The component itself is checked in a browser.
"""

import json
import re
from pathlib import Path

import pytest

from magic_collector.schemas.responses import DeckBuilderView


def _builder_data(html):
    """The page's JSON block (id "deck-builder-data")."""
    match = re.search(
        r'<script type="application/json" id="deck-builder-data">(.*?)</script>', html, re.S
    )
    assert match, "deck-builder-data block not found"
    return json.loads(match.group(1))


def _by_name(rows):
    return {r["name"]: r for r in rows}


def test_saved_deck_view_lists_both_zones_with_quantities_prices_and_totals(client, sample_data):
    response = client.get(f"/deck/{sample_data.deck_id}/builder")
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
    response = client.get("/deck/new/builder")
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
    view = _builder_data(client.get(f"/deck/{sample_data.deck_id}/builder").get_data(as_text=True))
    assert view["currency_symbol"] == "€"
    assert _by_name(view["main"])["Ember Bolt"]["price"] == 0.20


@pytest.mark.parametrize("path", ["/deck/{id}/builder", "/deck/new/builder"])
def test_the_page_data_is_exactly_the_response_model(client, sample_data, path):
    # frontend/deck-builder/src/lib/api.ts mirrors DeckBuilderView; the block must match it.
    html = client.get(path.format(id=sample_data.deck_id)).get_data(as_text=True)
    data = _builder_data(html)
    assert DeckBuilderView.model_validate(data).model_dump() == data


def test_an_unknown_deck_is_404(client):
    assert client.get("/deck/999999/builder").status_code == 404


# --- The bundle (ADR 0009, sections 3 and 7) ------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "src" / "magic_collector" / "static" / "build"
SOURCES = ROOT / "frontend" / "deck-builder" / "src"


def test_the_page_loads_the_committed_bundle_into_the_mount_element(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}/builder").get_data(as_text=True)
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


@pytest.mark.parametrize("path", ["/deck/{id}/builder", "/deck/new/builder"])
def test_the_page_has_the_shared_advanced_search_form_in_a_modal(client, sample_data, path):
    html = client.get(path.format(id=sample_data.deck_id)).get_data(as_text=True)
    assert 'id="deckAdvancedSearchModal"' in html
    assert re.search(
        r'<form[^>]+action="/api/deck_advanced_search"[^>]+id="deckAdvancedForm"', html
    )
    assert 'id="deckAdvancedResults"' in html  # the results component mounts here
    assert 'value="tst"' in html and 'value="xyz"' in html  # the set picker lists the sets
