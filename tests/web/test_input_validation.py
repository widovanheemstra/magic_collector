"""Collection and catalog endpoints parse their input: bad input answers 400 with field errors."""

import pytest


def _errors(resp):
    data = resp.get_json()
    assert resp.status_code == 400
    assert data["success"] is False and data["message"]
    return {e["field"] for e in data["errors"]}


@pytest.mark.parametrize(
    ("url", "body", "field"),
    [
        ("/add_to_collection", {}, "card_id"),
        ("/add_to_collection", {"card_id": "x", "quantity": 0}, "quantity"),
        ("/add_to_collection", {"card_id": "x", "quantity": "many"}, "quantity"),
        ("/update_collection_quantity", {"quantity": 2}, "card_id"),
        ("/bulk_add", {"cards": []}, "group_id"),
        ("/bulk_add", {"group_id": "abc"}, "group_id"),
        ("/api/resolve_cards", {"lines": "not a list"}, "lines"),
    ],
)
def test_invalid_json_bodies_answer_400_with_field_errors(client, url, body, field):
    assert field in _errors(client.post(url, json=body))


def test_a_non_json_body_is_a_validation_error_not_a_crash(client):
    assert "card_id" in _errors(client.post("/add_to_collection", data="nope"))


def test_card_by_name_requires_a_name(client):
    assert "name" in _errors(client.get("/api/card_by_name"))
    assert "name" in _errors(client.get("/api/card_by_name?name=%20%20"))


def test_card_names_without_a_query_is_an_empty_list(client):
    assert client.get("/api/card_names").get_json() == {"names": []}


def test_binder_card_actions_need_a_card_id(client, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    for action in ("add", "remove"):
        resp = client.post(f"/collection_groups/{favorites}/cards/{action}", json={})
        assert "card_id" in _errors(resp)


def test_binder_card_actions_still_accept_form_posts(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    ember = sample_data.card_ids["ember"]
    resp = client.post(f"/collection_groups/{favorites}/cards/add", data={"card_id": ember})
    assert resp.get_json() == {"success": True, "message": "Added to binder"}
    members = db.execute("SELECT card_id FROM binder_cards WHERE group_id = ?", (favorites,))
    assert ember in [r[0] for r in members]


def test_a_blank_binder_name_flashes_an_error_and_creates_nothing(client, db):
    before = db.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0]
    resp = client.post("/collection_groups", data={"name": "   "})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/collection")
    assert db.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0] == before
    assert "Invalid name" in client.get("/collection").get_data(as_text=True)


def test_a_blank_binder_rename_changes_nothing(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    resp = client.post(f"/collection_groups/{favorites}/update", data={"name": ""})
    assert resp.headers["Location"].endswith(f"/collection/{favorites}")
    name = db.execute("SELECT name FROM collection_groups WHERE id = ?", (favorites,)).fetchone()
    assert name[0] == "Favorites"


def test_bulk_add_to_an_unknown_binder_is_404(client, sample_data):
    resp = client.post("/bulk_add", json={"group_id": 99999, "cards": []})
    assert resp.status_code == 404
    assert resp.get_json() == {"success": False, "message": "Binder not found"}


def test_the_default_binder_cannot_be_deleted(client, db, sample_data):
    resp = client.post(f"/collection_groups/{sample_data.my_collection_id}/delete")
    assert resp.status_code == 400
    assert "cannot be deleted" in resp.get_json()["message"]


def test_refresh_card_escapes_the_card_id(client, scryfall):
    scryfall.card({"id": "x", "name": "X", "set": "tst"})
    resp = client.post("/refresh_card/%3Cb%3Ex")
    assert "<b>" not in resp.get_data(as_text=True)


@pytest.mark.parametrize(
    ("url", "body", "field"),
    [
        ("/api/selection/collection/add", {"card_ids": ["x" * 65]}, "card_ids"),
        ("/api/selection/collection/add", {"card_ids": ["bad id!"]}, "card_ids"),
        ("/api/selection/collection/add", {"card_ids": [f"c{i}" for i in range(1001)]}, "card_ids"),
        ("/api/selection/collection/add", {"card_ids": "abc"}, "card_ids"),
        ("/add_deck", {"name": "  "}, "name"),
    ],
)
def test_selection_and_deck_input_is_validated(client, url, body, field):
    assert field in _errors(client.post(url, json=body))


@pytest.mark.parametrize(
    ("args", "field"),
    [
        ({"cmc": "abc"}, "cmc"),
        ({"price_min": "-1"}, "price_min"),
        ({"price_max": "lots"}, "price_max"),
        ({"rarity": "legendary"}, "rarity"),
        ({"colors": "X"}, "colors"),
        ({"color_mode": "rainbow"}, "color_mode"),
        ({"page": "0"}, "page"),
    ],
)
def test_deck_advanced_search_rejects_bad_filters_with_field_errors(client, args, field):
    resp = client.get("/api/deck_advanced_search", query_string=args)
    assert any(f.startswith(field) for f in _errors(resp))


def test_search_page_stays_lenient_about_bad_filters(client, sample_data):
    resp = client.get("/search", query_string={"cmc": "abc", "rarity": "legendary", "page": "0"})
    assert resp.status_code == 200
