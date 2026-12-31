"""The server side of the deck builder, pinned before the Svelte rebuild.

Every route the builder page (``/deck/<id>``, ``/deck/new``) calls is covered
here or in the files named in ``.scratch/interactive-deckbuilder/checklist.md``:
the success path, the validation errors, CSRF, and an unknown deck (another
user's deck answers the same; see ``test_ownership.py``). The tests assert what
the routes answer and store, never how the page script calls them.

Three problems these tests show are reported, not fixed (ticket 02): the
page's Paste list form sends no ``deck_id`` or ``name``, which ``/update_deck``
refuses; the page asks ``/api/card_names`` without ``q``, which answers no
names, so the add-search autocomplete stays empty; and the right column calls
a deck fully owned when only its card names are all known.
"""

import json
import re

import pytest

ART = "https://cards.scryfall.io/art_crop/front/a/b/ab.jpg"


def _rows(db, deck_id):
    """The deck's card rows as {(name, is_sideboard): quantity}."""
    return {
        (r["card_name"], bool(r["is_sideboard"])): r["quantity"]
        for r in db.execute(
            "SELECT card_name, quantity, is_sideboard FROM deck_cards WHERE deck_id = ?",
            (deck_id,),
        )
    }


def _deck_data(html):
    """The page's JSON block (id "deck-data")."""
    match = re.search(r'<script type="application/json" id="deck-data">(.*?)</script>', html)
    assert match, "deck-data block not found"
    return json.loads(match.group(1))


def _card_change(client, deck_id, **body):
    return client.post(f"/deck/{deck_id}/cards", json=body)


# --- The page --------------------------------------------------------------------------------


def test_builder_page_renders_rows_with_name_zone_and_quantity(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert re.search(r'data-name="Ember Bolt"\s+data-side="0" data-qty="4"', html)
    assert re.search(r'data-name="Steel Guardian"\s+data-side="1" data-qty="1"', html)
    assert "Main · 6" in html and "Sideboard · 1" in html
    data = _deck_data(html)
    assert data["id"] == sample_data.deck_id and data["is_new"] is False
    assert data["name"] == "Test Burn" and data["format"] == "standard"


def test_new_deck_page_data_has_no_id(client):
    # test_decks.py checks that /deck/new stores nothing.
    data = _deck_data(client.get("/deck/new").get_data(as_text=True))
    assert data["id"] is None and data["is_new"] is True
    assert data["name"] == "Untitled deck"


@pytest.mark.parametrize("mode", ["type", "color", "cmc", "name"])
def test_builder_page_groups_rows_by_the_chosen_mode(client, sample_data, mode):
    html = client.get(f"/deck/{sample_data.deck_id}?group={mode}").get_data(as_text=True)
    assert f'group={mode}">' in html
    assert re.search(rf'class="dropdown-item is-active"\s+href="[^"]*group={mode}"', html)


def _group_titles(html):
    main = html.split('id="tab-main"', 1)[1].split('id="tab-side"', 1)[0]
    return re.findall(r'<div class="mc-db-group-head"><span>([^<]+)</span>', main)


@pytest.mark.parametrize(
    "mode, titles",
    [
        ("type", ["Creatures", "Instants"]),
        ("cmc", ["Mana value 1", "Mana value 2"]),
        ("name", ["E", "T"]),
    ],
)
def test_main_deck_rows_are_grouped_under_the_modes_titles(client, sample_data, mode, titles):
    html = client.get(f"/deck/{sample_data.deck_id}?group={mode}").get_data(as_text=True)
    assert _group_titles(html) == titles


def test_header_meta_line_shows_format_card_count_and_value(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    meta = re.search(r'<span class="mc-db-meta">(.*?)</span>', html, flags=re.S).group(1)
    # USD: 4 x 0.25 + 2 x 1.50 + 1 x 3.00 (the sideboard counts too).
    assert " ".join(meta.split()) == "standard · 7 cards · $7.00"
    assert '<a href="/decks">Decks</a>' in html
    assert 'src="https://svgs.scryfall.io/card-symbols/R.svg"' in html
    assert 'src="https://svgs.scryfall.io/card-symbols/U.svg"' in html


def test_rows_say_whether_you_own_the_card(client, sample_data, seed):
    seed.card("Steel Twin", collector_number="7")  # known, not owned
    deck_id = seed.deck(
        "Labels",
        main=[("Ember Bolt", 2), ("Tide Caller", 4), ("Steel Twin", 1), ("Ghost Card", 1)],
    )
    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    labels = {
        name: " ".join(label.split())
        for name, label in re.findall(
            r'data-name="([^"]+)".*?<span class="mc-db-row-own[^"]*">(.*?)</span>', html, re.S
        )
    }
    assert labels == {
        "Ember Bolt": "Owned",
        "Tide Caller": "Have 2",
        "Steel Twin": "Missing",
        "Ghost Card": "Not found",
    }


def test_an_unknown_group_mode_falls_back_to_type(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}?group=bogus").get_data(as_text=True)
    assert re.search(r'class="dropdown-item is-active"\s+href="[^"]*group=type"', html)


def test_missing_cards_from_a_pasted_list_are_named_on_the_page(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}?missing=Foo%20Card|Bar%20Card").get_data(
        as_text=True
    )
    assert "2 cards couldn't be found: Foo Card, Bar Card" in html


# --- The right column: preview, ownership, curve, checks ------------------------------------


def _checks(html):
    block = re.search(r'<ul class="mc-db-checks">(.*?)</ul>', html, flags=re.S).group(1)
    return re.findall(r"<li>(.*?)</li>", block)


def test_right_column_counts_owned_copies_names_unknown_cards_and_checks(client, sample_data, seed):
    # Tide Caller: 2 owned of 4; "Ghost Card" is not in the card catalog.
    deck_id = seed.deck("Mixed", main=[("Tide Caller", 4), ("Ghost Card", 1)])
    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    assert '<div class="mc-db-own-num">2 / 5 <span class="mc-muted">owned</span></div>' in html
    assert "<span>Missing 1:</span> Ghost Card." in html
    assert 'id="showMissingBtn"' in html
    assert re.search(r'class="mc-db-row is-missing" data-name="Ghost Card"', html)
    assert _checks(html) == ["5 cards · 2 unique", "Colors: U", "1 missing from your collection"]


def test_right_column_calls_a_deck_of_known_cards_fully_owned_even_when_it_is_not(
    client, sample_data, seed
):
    # "Missing" here means "not in the card catalog": 2 of 4 Tide Callers are
    # owned, yet the page says every card is owned (reported in ticket 02).
    deck_id = seed.deck("Short", main=[("Tide Caller", 4)])
    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    assert '<div class="mc-db-own-num">2 / 4 <span class="mc-muted">owned</span></div>' in html
    assert "Every card is in your collection." in html
    assert _checks(html)[-1] == "All cards owned"
    assert 'id="showMissingBtn"' not in html


def test_mana_curve_counts_main_deck_copies_by_mana_value(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    bars = re.findall(
        r'<div class="mc-db-curve-col" title="(\d+) cards?">\s*'
        r'<div class="mc-db-curve-bar"><span data-pct-height="(\d+)"></span></div>\s*'
        r'<span class="mc-db-curve-label">([^<]+)</span>',
        html,
    )
    # Ember Bolt (1) x4 and Tide Caller (2) x2; the sideboard's Steel Guardian is left out.
    assert bars == [("4", "100", "1"), ("2", "50", "2")]


def test_preview_is_the_image_of_the_card_with_most_copies(client, seed):
    seed.set("tst")
    seed.card("Painted Drake", image_uris={"normal": ART})
    seed.card("Plain Card", collector_number="2")
    deck_id = seed.deck("Pictures", main=[("Plain Card", 4), ("Painted Drake", 2)])
    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    assert f'<img class="mc-db-preview-img" src="{ART}"' in html


# --- POST /deck/<id>/cards: steppers, add, move, remove ---------------------------------------


def test_adding_a_new_card_creates_its_row_and_answers_the_zone_totals(client, sample_data, db):
    resp = _card_change(client, sample_data.deck_id, name="Steel Guardian", quantity=1)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True and body["message"] == "Saved"
    assert (body["main_total"], body["side_total"]) == (7, 1)
    assert isinstance(body["value"], float)
    assert _rows(db, sample_data.deck_id)[("Steel Guardian", False)] == 1


def test_setting_a_quantity_replaces_the_rows_quantity(client, sample_data, db):
    body = _card_change(client, sample_data.deck_id, name="Ember Bolt", quantity=3).get_json()
    assert (body["main_total"], body["side_total"]) == (5, 1)
    assert _rows(db, sample_data.deck_id)[("Ember Bolt", False)] == 3


def test_quantity_zero_removes_the_row(client, sample_data, db):
    body = _card_change(client, sample_data.deck_id, name="Tide Caller", quantity=0).get_json()
    assert body["success"] is True and body["main_total"] == 4
    assert ("Tide Caller", False) not in _rows(db, sample_data.deck_id)


def test_moving_a_card_sets_the_destination_and_drops_the_source(client, sample_data, db):
    body = _card_change(
        client, sample_data.deck_id, name="Tide Caller", quantity=2, is_sideboard=True, move=True
    ).get_json()
    assert (body["main_total"], body["side_total"]) == (4, 3)
    rows = _rows(db, sample_data.deck_id)
    assert rows[("Tide Caller", True)] == 2 and ("Tide Caller", False) not in rows


def test_the_first_card_with_art_becomes_the_deck_cover(client, seed, db):
    seed.set("tst")
    seed.card("Painted Drake", image_uris={"art_crop": ART, "normal": ART})
    deck_id = seed.deck("Empty", main=[])
    _card_change(client, deck_id, name="Painted Drake", quantity=1)
    assert db.execute("SELECT image_url FROM decks WHERE id = ?", (deck_id,)).fetchone()[0] == ART


def test_a_card_scryfall_does_not_know_is_refused_and_not_stored(client, sample_data, db, scryfall):
    resp = _card_change(client, sample_data.deck_id, name="No Such Card", quantity=1)
    assert resp.status_code == 400
    assert resp.get_json() == {"success": False, "message": '"No Such Card" not found on Scryfall'}
    assert ("No Such Card", False) not in _rows(db, sample_data.deck_id)


@pytest.mark.parametrize(
    "body, field",
    [
        ({"quantity": 1}, "name"),
        ({"name": "", "quantity": 1}, "name"),
        ({"name": "Ember Bolt", "quantity": 100_001}, "quantity"),
        ({"name": "Ember Bolt", "quantity": "many"}, "quantity"),
    ],
)
def test_an_invalid_card_change_is_refused_with_a_field_error(client, sample_data, db, body, field):
    before = _rows(db, sample_data.deck_id)
    resp = _card_change(client, sample_data.deck_id, **body)
    assert resp.status_code == 400
    answer = resp.get_json()
    assert answer["success"] is False and answer["message"].startswith(f"Invalid {field}:")
    assert [e["field"] for e in answer["errors"]] == [field]
    assert _rows(db, sample_data.deck_id) == before


def test_a_card_change_on_an_unknown_deck_is_404(client, sample_data):
    resp = _card_change(client, 999_999, name="Ember Bolt", quantity=1)
    assert resp.status_code == 404 and resp.get_json()["success"] is False


# --- Warnings ---------------------------------------------------------------------------------


def test_warnings_of_an_unknown_deck_answer_404_with_no_warnings(client):
    resp = client.get("/api/deck/999999/warnings")
    assert resp.status_code == 404
    assert resp.get_json() == {"warnings": [], "error": "Deck not found"}


# --- Add-search panel: /api/card_search and the autocomplete ----------------------------------


def _picker(client, q, scope=None):
    args = {"q": q} if scope is None else {"q": q, "scope": scope}
    return client.get("/api/card_search", query_string=args)


def test_card_search_lists_owned_cards_first_by_default(client, seed, sample_data):
    seed.card("Ember Spark", collector_number="2")  # not owned
    results = _picker(client, "Ember").get_json()["results"]
    assert [(r["name"], r["own"]) for r in results] == [("Ember Bolt", 4), ("Ember Spark", 0)]
    first = results[0]
    assert set(first) == {"name", "mana_cost", "type_line", "own", "price", "image", "art_crop"}
    assert first["mana_cost"] == "{R}" and first["type_line"] == "Instant"


def test_card_search_owned_only_leaves_out_cards_you_do_not_own(client, seed, sample_data):
    seed.card("Ember Spark", collector_number="2")
    names = [r["name"] for r in _picker(client, "Ember", "owned_only").get_json()["results"]]
    assert names == ["Ember Bolt"]


def test_card_search_all_lists_every_match_by_name(client, seed, sample_data):
    seed.card("Ember Ash", collector_number="3")
    names = [r["name"] for r in _picker(client, "Ember", "all").get_json()["results"]]
    assert names == ["Ember Ash", "Ember Bolt"]


def test_card_search_needs_two_characters(client, sample_data):
    assert _picker(client, "E").get_json() == {"results": []}


def test_card_search_refuses_an_unknown_scope(client, sample_data):
    resp = _picker(client, "Ember", "everything")
    assert resp.status_code == 400
    assert [e["field"] for e in resp.get_json()["errors"]] == ["scope"]


def test_card_names_without_a_query_answer_no_names(client, sample_data):
    # The builder page asks exactly this for its autocomplete list, so that
    # list stays empty (reported in ticket 02, not fixed).
    assert client.get("/api/card_names").get_json() == {"names": []}
    named = client.get("/api/card_names", query_string={"q": "Em"}).get_json()
    assert named == {"names": ["Ember Bolt"]}


# --- Empty deck, delete deck --------------------------------------------------------------------


def test_emptying_a_deck_removes_its_cards_and_keeps_the_deck(client, sample_data, db):
    resp = client.post(f"/deck/{sample_data.deck_id}/clear")
    answer = resp.get_json()
    assert (answer["success"], answer["message"]) == (True, "Deck emptied")
    assert _rows(db, sample_data.deck_id) == {}
    name = db.execute("SELECT name FROM decks WHERE id = ?", (sample_data.deck_id,)).fetchone()
    assert name[0] == "Test Burn"


def test_emptying_an_unknown_deck_is_404(client):
    assert client.post("/deck/999999/clear").status_code == 404


def test_deleting_a_deck_removes_it_and_its_cards(client, sample_data, db):
    resp = client.post("/delete_deck", json={"deck_id": sample_data.deck_id})
    assert resp.get_json() == {"success": True, "message": "Deck deleted successfully"}
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM deck_cards").fetchone()[0] == 0


@pytest.mark.parametrize("body", [{}, {"deck_id": 0}, {"deck_id": "x"}])
def test_deleting_without_a_valid_deck_id_is_refused(client, sample_data, db, body):
    resp = client.post("/delete_deck", json=body)
    assert resp.status_code == 400
    assert [e["field"] for e in resp.get_json()["errors"]] == ["deck_id"]
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 1


# --- Add deck to collection --------------------------------------------------------------------


def test_adding_an_empty_deck_to_the_collection_is_refused(client, seed):
    deck_id = seed.deck("Nothing", main=[])
    resp = client.post(f"/deck/{deck_id}/add_to_collection")
    assert resp.status_code == 400
    assert resp.get_json() == {"success": False, "message": "This deck has no cards to add"}


def test_adding_an_unknown_deck_to_the_collection_is_404(client):
    assert client.post("/deck/999999/add_to_collection").status_code == 404


# --- Edit deck modal and Paste list: POST /update_deck -----------------------------------------


def test_the_edit_modal_saves_the_header_and_keeps_the_cards(client, sample_data, db):
    before = _rows(db, sample_data.deck_id)
    resp = client.post(
        "/update_deck",
        data={
            "deck_id": sample_data.deck_id,
            "name": "Burn v2",
            "description": "Faster",
            "format": "modern",
            "image_url": "",
        },
    )
    answer = resp.get_json()
    assert (answer["success"], answer["message"]) == (True, "Deck updated")
    assert (answer["deck_id"], answer["missing_cards"]) == (sample_data.deck_id, [])
    row = db.execute(
        "SELECT name, description, format FROM decks WHERE id = ?", (sample_data.deck_id,)
    ).fetchone()
    assert tuple(row) == ("Burn v2", "Faster", "modern")
    assert _rows(db, sample_data.deck_id) == before


def test_the_edit_modal_refuses_a_blank_name(client, sample_data, db):
    resp = client.post("/update_deck", data={"deck_id": sample_data.deck_id, "name": ""})
    assert resp.status_code == 400
    assert [e["field"] for e in resp.get_json()["errors"]] == ["name"]
    name = db.execute("SELECT name FROM decks WHERE id = ?", (sample_data.deck_id,)).fetchone()
    assert name[0] == "Test Burn"


def test_a_pasted_list_replaces_the_cards_and_reports_unknown_names(
    client, sample_data, db, scryfall
):
    resp = client.post(
        "/update_deck",
        data={
            "deck_id": sample_data.deck_id,
            "name": "Test Burn",
            "main_deck_text": "3 Ember Bolt\n1 No Such Card",
            "sideboard_text": "2 Tide Caller",
        },
    )
    body = resp.get_json()
    assert body["success"] is True and body["deck_id"] == sample_data.deck_id
    assert body["missing_cards"] == ["No Such Card"]
    assert _rows(db, sample_data.deck_id) == {("Ember Bolt", False): 3, ("Tide Caller", True): 2}


def test_the_paste_form_as_the_page_sends_it_is_refused(client, sample_data, db):
    # The page's Paste list form holds only the two text areas: no deck_id, no
    # name. /update_deck needs a name, so pasting into a saved deck always
    # fails (reported in ticket 02, not fixed).
    before = _rows(db, sample_data.deck_id)
    resp = client.post(
        "/update_deck", data={"main_deck_text": "4 Ember Bolt", "sideboard_text": ""}
    )
    assert resp.status_code == 400
    assert resp.get_json()["message"] == "Invalid name: Field required"
    assert _rows(db, sample_data.deck_id) == before
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 1


def test_updating_an_unknown_deck_is_404(client):
    resp = client.post("/update_deck", data={"deck_id": 999_999, "name": "Nope"})
    assert resp.status_code == 404


# --- Save a new deck: POST /api/deck/save_draft ------------------------------------------------


def test_saving_a_draft_merges_lines_drops_unknown_cards_and_reports_them(
    client, sample_data, db, scryfall
):
    resp = client.post(
        "/api/deck/save_draft",
        json={
            "name": "  ",
            "cards": [
                {"name": "Ember Bolt", "quantity": 2},
                {"name": "Ember Bolt", "quantity": 1},
                {"name": "Tide Caller", "quantity": 0},
                {"name": "No Such Card", "quantity": 1},
            ],
        },
    )
    body = resp.get_json()
    assert body["success"] is True and body["missing_cards"] == ["No Such Card"]
    assert body["name"] == "Untitled deck"
    assert _rows(db, body["deck_id"]) == {("Ember Bolt", False): 3}


def test_saving_a_draft_refuses_malformed_card_lines(client, db):
    resp = client.post("/api/deck/save_draft", json={"name": "Bad", "cards": "4 Ember Bolt"})
    assert resp.status_code == 400
    assert [e["field"] for e in resp.get_json()["errors"]] == ["cards"]
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0


# --- CSRF on every write the builder makes ------------------------------------------------------


BUILDER_WRITES = {
    "card-row": ("/deck/{deck}/cards", {"json": {"name": "Ember Bolt", "quantity": 1}}),
    "clear": ("/deck/{deck}/clear", {}),
    "add-to-collection": ("/deck/{deck}/add_to_collection", {}),
    "rename": ("/api/deck/{deck}/rename", {"json": {"name": "Forged"}}),
    "save-draft": ("/api/deck/save_draft", {"json": {"name": "Forged"}}),
    "delete": ("/delete_deck", {"json": {"deck_id": "{deck}"}}),
    "update": ("/update_deck", {"data": {"deck_id": "{deck}", "name": "Forged"}}),
}


def _snapshot(db, deck_id):
    """What a builder write could change: the deck's rows, the decks, the pool size."""
    return (
        _rows(db, deck_id),
        [tuple(r) for r in db.execute("SELECT id, name FROM decks")],
        db.execute("SELECT COUNT(*) FROM user_collection").fetchone()[0],
    )


def _with_deck(value, deck_id):
    if isinstance(value, dict):
        return {k: _with_deck(v, deck_id) for k, v in value.items()}
    return deck_id if value == "{deck}" else value


@pytest.mark.parametrize("write", list(BUILDER_WRITES))
def test_every_builder_write_needs_the_csrf_token(raw_client, sample_data, db, write):
    url, kwargs = BUILDER_WRITES[write]
    deck_id = sample_data.deck_id
    before = _snapshot(db, deck_id)
    resp = raw_client.post(url.format(deck=deck_id), **_with_deck(kwargs, deck_id))
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
    assert _snapshot(db, deck_id) == before
