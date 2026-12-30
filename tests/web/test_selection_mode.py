"""Tickets 06 & 08: the reusable selection widget and its four actions.

Seams: the Flask test client against the throwaway SQLite database, the
rendered set overview and search results, and the resulting database rows /
export payload. Selection persists per scope in the partial's sessionStorage
key; search scopes by query/filters (page excluded) so selections survive
pagination and reset when the search changes.
"""

import re
from contextlib import closing

from conftest import connect


def _pool_rows(card_id):
    with closing(connect()) as conn:
        return {
            bool(is_foil): qty
            for is_foil, qty in conn.execute(
                "SELECT is_foil, quantity FROM user_collection WHERE card_id = ?",
                (card_id,),
            )
        }


def test_set_overview_renders_selection_mode_toggle_and_selectable_tiles(client, sample_data):
    html = client.get("/cards/tst").get_data(as_text=True)

    assert "data-selection-toggle" in html
    assert 'data-selection-action="collection"' in html
    assert 'data-selection-action="binder"' in html
    assert 'data-selection-action="deck"' in html
    assert 'data-selection-action="export"' in html
    assert "data-selection-all" in html
    # Tiles expose the ids/names the reusable partial binds to.
    ember = sample_data.card_ids["ember"]
    assert f'data-card-id="{ember}"' in html
    assert 'data-card-name="Ember Bolt"' in html
    # Selection config is scoped to this set and its export filename stem.
    assert '"set-tst"' in html
    assert '"tst"' in html


def test_collection_preview_shows_before_after_quantities(client, seed, sample_data):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post(
        "/api/selection/collection/preview",
        json={
            "card_ids": [ember, steel, unowned],
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["count"] == 3
    by_id = {item["card_id"]: item for item in data["items"]}
    assert by_id[ember]["name"] == "Ember Bolt"
    # Ember: 3 non-foil before -> 4 after; Steel 1 -> 2; unowned 0 -> 1.
    assert (by_id[ember]["before"], by_id[ember]["after"]) == (3, 4)
    assert (by_id[steel]["before"], by_id[steel]["after"]) == (1, 2)
    assert (by_id[unowned]["before"], by_id[unowned]["after"]) == (0, 1)


def test_selection_add_to_collection_increments_pool_nonfoil_in_my_collection(
    client, db, sample_data
):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]

    resp = client.post(
        "/api/selection/collection/add",
        json={
            "card_ids": [ember, steel],
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True
    assert resp.get_json()["added"] == 2

    # Incremented existing non-foil quantities; Ember's foil copy untouched.
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert _pool_rows(steel) == {False: 2}
    # No binder membership was created by adding to collection.
    assert (
        db.execute("SELECT COUNT(*) FROM binder_cards WHERE card_id = ?", (ember,)).fetchone()[0]
        == 0
    )


def test_selection_add_to_collection_creates_unowned_card_as_nonfoil(client, db, seed, sample_data):
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post("/api/selection/collection/add", json={"card_ids": [unowned]})
    assert resp.get_json()["success"] is True
    assert _pool_rows(unowned) == {False: 1}


def test_selection_add_to_existing_binder_is_membership_only(client, db, sample_data):
    ember = sample_data.card_ids["ember"]
    favorites = sample_data.binder_ids["favorites"]

    resp = client.post(
        "/api/selection/binder",
        json={
            "card_ids": [ember],
            "binder_id": favorites,
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["binder_id"] == favorites

    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?", (favorites, ember)
        ).fetchone()
        is not None
    )
    # Pool ownership unchanged by picking into a binder.
    assert _pool_rows(ember) == {False: 3, True: 1}


def test_selection_add_to_new_binder_inline_name_becomes_first_members(client, db, sample_data):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]

    resp = client.post(
        "/api/selection/binder",
        json={
            "card_ids": [ember, steel],
            "new_name": "Mono Red",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True

    group = db.execute("SELECT id, name FROM collection_groups WHERE name = 'Mono Red'").fetchone()
    assert group is not None
    assert data["binder_id"] == group["id"]
    members = {
        r[0]
        for r in db.execute("SELECT card_id FROM binder_cards WHERE group_id = ?", (group["id"],))
    }
    assert members == {ember, steel}
    assert _pool_rows(ember) == {False: 3, True: 1}
    assert _pool_rows(steel) == {False: 1}


def test_selection_add_to_existing_deck_merges_by_card_name(client, db, sample_data):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]
    deck_id = sample_data.deck_id
    # Deck already has 4 Ember Bolt (main), no Steel Guardian in main (side only).
    resp = client.post(
        "/api/selection/deck",
        json={
            "card_ids": [ember, steel],
            "deck_id": deck_id,
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True
    assert resp.get_json()["deck_id"] == deck_id

    ember_qty = db.execute(
        "SELECT quantity FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = 0",
        (deck_id, "Ember Bolt"),
    ).fetchone()["quantity"]
    assert ember_qty == 5
    steel_main = db.execute(
        "SELECT quantity FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = 0",
        (deck_id, "Steel Guardian"),
    ).fetchone()
    assert steel_main["quantity"] == 1


def test_selection_add_to_new_deck_creates_prefilled_deck(client, db, sample_data):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]

    resp = client.post(
        "/api/selection/deck",
        json={
            "card_ids": [ember, steel],
            "new_name": "Selected Deck",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True

    deck = db.execute("SELECT id, name FROM decks WHERE name = 'Selected Deck'").fetchone()
    assert deck is not None
    assert data["deck_id"] == deck["id"]
    rows = {
        (r["card_name"], r["quantity"], r["is_sideboard"])
        for r in db.execute(
            "SELECT card_name, quantity, is_sideboard FROM deck_cards WHERE deck_id = ?",
            (deck["id"],),
        )
    }
    assert rows == {("Ember Bolt", 1, 0), ("Steel Guardian", 1, 0)}


def test_selection_add_to_binder_skips_unowned_cards(client, db, seed, sample_data):
    ember = sample_data.card_ids["ember"]
    favorites = sample_data.binder_ids["favorites"]
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post(
        "/api/selection/binder",
        json={
            "card_ids": [ember, unowned],
            "binder_id": favorites,
        },
    )
    assert resp.get_json()["success"] is True
    assert resp.get_json()["added"] == 1
    members = {
        r[0]
        for r in db.execute("SELECT card_id FROM binder_cards WHERE group_id = ?", (favorites,))
    }
    assert ember in members
    assert unowned not in members


def test_selection_new_binder_with_only_unowned_cards_is_rejected(client, db, seed, sample_data):
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post(
        "/api/selection/binder",
        json={
            "card_ids": [unowned],
            "new_name": "Wishlist",
        },
    )
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
    assert db.execute("SELECT 1 FROM collection_groups WHERE name = 'Wishlist'").fetchone() is None


def test_selection_duplicate_ids_are_deduped_and_unknown_ids_rejected(client, sample_data):
    ember = sample_data.card_ids["ember"]

    preview = client.post(
        "/api/selection/collection/preview",
        json={
            "card_ids": [ember, ember],
        },
    ).get_json()
    assert preview["count"] == 1

    for url in (
        "/api/selection/collection/preview",
        "/api/selection/collection/add",
        "/api/selection/collection/remove_one",
        "/api/selection/collection/delete",
        "/api/selection/binder",
        "/api/selection/deck",
        "/api/selection/export",
    ):
        resp = client.post(url, json={"card_ids": ["missing-card"]})
        assert resp.status_code == 400, url


def test_selection_remove_one_takes_a_non_foil_copy_first_then_foil(client, db, seed, sample_data):
    ember = sample_data.card_ids["ember"]  # 3 non-foil + 1 foil
    tide = sample_data.card_ids["tide"]  # 2 non-foil
    foil_only = seed.card("Shiny Thing", set_code="tst", collector_number="40")
    seed.quantity(foil_only, 2, is_foil=True)
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post(
        "/api/selection/collection/remove_one",
        json={"card_ids": [ember, tide, foil_only, unowned]},
    )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["removed"] == 3
    assert _pool_rows(ember) == {False: 2, True: 1}
    assert _pool_rows(tide) == {False: 1}
    assert _pool_rows(foil_only) == {True: 1}
    assert _pool_rows(unowned) == {}


def test_selection_remove_one_of_the_last_copy_leaves_binders_too(client, db, seed, sample_data):
    steel = sample_data.card_ids["steel"]  # 1 non-foil copy
    favorites = sample_data.binder_ids["favorites"]
    client.post(f"/collection_groups/{favorites}/cards/add", json={"card_id": steel})

    client.post("/api/selection/collection/remove_one", json={"card_ids": [steel]})

    assert _pool_rows(steel) == {}
    members = db.execute("SELECT COUNT(*) FROM binder_cards WHERE card_id = ?", (steel,))
    assert members.fetchone()[0] == 0


def test_selection_remove_one_rejects_selection_without_owned_cards(client, seed, sample_data):
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post("/api/selection/collection/remove_one", json={"card_ids": [unowned]})

    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_selection_bar_offers_add_remove_and_delete(client, sample_data):
    html = client.get("/collection/owned").get_data(as_text=True)
    for action in ("collection", "collection-remove", "collection-delete"):
        assert f'data-selection-action="{action}"' in html
    assert ">Remove from collection<" in html


def test_selection_delete_removes_owned_cards_completely(client, db, seed, sample_data):
    ember = sample_data.card_ids["ember"]
    tide = sample_data.card_ids["tide"]
    favorites = sample_data.binder_ids["favorites"]
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post(
        "/api/selection/collection/delete",
        json={
            "card_ids": [ember, tide, unowned],
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["removed"] == 2

    # Both finishes and all binder memberships are gone.
    assert _pool_rows(ember) == {}
    assert _pool_rows(tide) == {}
    assert (
        db.execute(
            "SELECT COUNT(*) FROM binder_cards WHERE card_id IN (?, ?)", (ember, tide)
        ).fetchone()[0]
        == 0
    )
    # The unowned card had nothing to remove.
    assert _pool_rows(unowned) == {}


def test_selection_delete_rejects_selection_without_owned_cards(client, seed, sample_data):
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post("/api/selection/collection/delete", json={"card_ids": [unowned]})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_selection_export_downloads_arena_text_named_for_the_set(client, sample_data):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]

    resp = client.post(
        "/api/selection/export",
        json={
            "card_ids": [ember, steel],
            "set_code": "tst",
        },
    )
    assert resp.status_code == 200
    assert resp.mimetype == "text/plain"
    assert "attachment" in resp.headers["Content-Disposition"]
    assert "tst-selection.txt" in resp.headers["Content-Disposition"]
    assert resp.get_data(as_text=True) == "1 Ember Bolt\n1 Steel Guardian\n"


def test_selection_options_list_binders_excluding_my_collection_and_decks(client, sample_data):
    resp = client.get("/api/selection/options")
    data = resp.get_json()
    assert data["success"] is True
    binder_names = {b["name"] for b in data["binders"]}
    assert binder_names == {"Favorites"}
    assert {d["name"] for d in data["decks"]} == {"Test Burn"}


def test_selection_routes_reject_empty_selection(client):
    for url in (
        "/api/selection/collection/preview",
        "/api/selection/collection/add",
        "/api/selection/collection/delete",
        "/api/selection/binder",
        "/api/selection/deck",
        "/api/selection/export",
    ):
        resp = client.post(url, json={"card_ids": []})
        assert resp.status_code == 400, url


# --- Ticket 08: selection mode on search results ----------------------------


def _search_scope(html):
    match = re.search(r'"scope":\s*"([^"]+)"', html)
    assert match, "selection partial config missing"
    return match.group(1)


def test_search_results_render_the_shared_selection_widget(client, sample_data):
    html = client.get("/search", query_string={"q": "Ember"}).get_data(as_text=True)

    # Same reusable partial as the set overview: no forked component.
    assert len(re.findall(r"<button[^>]*data-selection-toggle[ >]", html)) == 1
    assert 'data-selection-action="collection"' in html
    assert 'data-selection-action="binder"' in html
    assert 'data-selection-action="deck"' in html
    assert 'data-selection-action="collection-delete"' in html
    assert 'data-selection-action="export"' in html
    assert "data-selection-all" in html
    assert 'id="searchResults"' in html
    assert '"#searchResults"' in html
    ember = sample_data.card_ids["ember"]
    assert f'data-card-id="{ember}"' in html
    assert 'data-card-name="Ember Bolt"' in html


def test_search_selection_persists_across_pages_and_resets_when_query_changes(
    client, seed, sample_data
):
    for i in range(61):
        seed.card(
            f"Ember Filler {i:02d}",
            set_code="tst",
            collector_number=str(i + 10),
            type_line="Instant",
            oracle_text="Deal 1 damage.",
        )

    page1 = client.get("/search", query_string={"q": "Ember"}).get_data(as_text=True)
    page2 = client.get("/search", query_string={"q": "Ember", "page": "2"}).get_data(as_text=True)
    other = client.get("/search", query_string={"q": "Guardian"}).get_data(as_text=True)

    # Same query/filter scope across pagination; page number is not part of it.
    # The partial keys sessionStorage by this scope, so a card picked on page 1
    # is restored on page 2 and included in the action payloads.
    assert _search_scope(page1) == _search_scope(page2)
    script = client.get("/static/js/selection-mode.js").get_data(as_text=True)
    assert 'src="/static/js/selection-mode.js?v=' in page2
    assert "mc-selection:" in script and "sessionStorage.getItem(STORAGE_KEY)" in script
    # A different search starts with a fresh selection scope.
    assert _search_scope(page1) != _search_scope(other)


def test_full_action_flow_from_search_results(client, db, sample_data):
    html = client.get("/search", query_string={"q": "Guardian"}).get_data(as_text=True)
    steel = sample_data.card_ids["steel"]
    # The card id comes straight from the rendered search results grid.
    found = re.findall(r'data-card-id="([^"]+)"', html)
    assert steel in found
    card_ids = [steel]

    preview = client.post(
        "/api/selection/collection/preview", json={"card_ids": card_ids}
    ).get_json()
    assert preview["success"] is True
    assert (preview["items"][0]["before"], preview["items"][0]["after"]) == (1, 2)

    add = client.post("/api/selection/collection/add", json={"card_ids": card_ids}).get_json()
    assert add["success"] is True
    assert _pool_rows(steel) == {False: 2}

    binder = client.post(
        "/api/selection/binder",
        json={
            "card_ids": card_ids,
            "new_name": "Search Picks",
        },
    ).get_json()
    assert binder["success"] is True
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (binder["binder_id"], steel),
        ).fetchone()
        is not None
    )

    deck = client.post(
        "/api/selection/deck",
        json={
            "card_ids": card_ids,
            "new_name": "Search Deck",
        },
    ).get_json()
    assert deck["success"] is True
    assert (
        db.execute(
            "SELECT quantity FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = 0",
            (deck["deck_id"], "Steel Guardian"),
        ).fetchone()["quantity"]
        == 1
    )

    export = client.post("/api/selection/export", json={"card_ids": card_ids})
    assert export.status_code == 200
    assert "selection.txt" in export.headers["Content-Disposition"]
    assert export.get_data(as_text=True) == "1 Steel Guardian\n"


def test_selection_remove_one_never_touches_another_users_pool(client, seed, sample_data):
    ember = sample_data.card_ids["ember"]
    client.login_as(seed.user("intruder"))

    resp = client.post("/api/selection/collection/remove_one", json={"card_ids": [ember]})

    assert resp.status_code == 400
    assert _pool_rows(ember) == {False: 3, True: 1}
