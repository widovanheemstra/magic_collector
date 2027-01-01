"""The routes the deck builder calls, pinned before the Svelte rebuild (ticket 02).

Every route the builder page (``/deck/<id>``, ``/deck/new``) calls is covered
here or in the files named in ``.scratch/interactive-deckbuilder/checklist.md``:
the success path, the validation errors, CSRF, and an unknown deck (another
user's deck answers the same; see ``test_ownership.py``). The tests assert what
the routes answer and store, never how the page script calls them. The page
itself and the view it renders are in ``test_deck_builder_view.py``.
"""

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


def _card_change(client, deck_id, **body):
    return client.post(f"/deck/{deck_id}/cards", json=body)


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
    # The autocomplete sends the typed text (checklist 3.6); without it there are no names.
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


def test_a_paste_without_a_deck_name_is_refused(client, sample_data, db):
    # The old page sent only the two text areas (checklist 6.4); the builder sends the
    # deck's id and name with them.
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
    "cover": ("/deck/{deck}/cover", {"json": {"name": "Ember Bolt"}}),
    "commander": ("/deck/{deck}/commander", {"json": {"name": "Ember Bolt"}}),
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
        [tuple(r) for r in db.execute("SELECT id, name, image_url, image_card_id FROM decks")],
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
