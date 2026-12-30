"""Ticket 05: binders are views over the single pool.

Seams: the Flask test client against the throwaway SQLite database, plus the
rendered HTML and resulting database rows. Assertions are external behavior.
"""

import re

from conftest import stat_boxes


def _pool_rows(db, card_id):
    return {
        bool(row["is_foil"]): row["quantity"]
        for row in db.execute(
            "SELECT is_foil, quantity FROM user_collection WHERE card_id = ?",
            (card_id,),
        )
    }


def _memberships(db, group_id):
    return {
        row["card_id"]
        for row in db.execute("SELECT card_id FROM binder_cards WHERE group_id = ?", (group_id,))
    }


def _qty_span(card_id, finish, quantity):
    return f'id="qty-{card_id}-{finish}" data-finish="{finish}">{quantity}<'


def test_binder_page_shows_pool_foil_split_and_remove_control(client, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    ember = sample_data.card_ids["ember"]
    # Ember is owned in the pool (3 non-foil, 1 foil); pick it into Favorites.
    client.post(f"/collection_groups/{favorites}/cards/add", json={"card_id": ember})

    html = client.get(f"/collection/{favorites}").get_data(as_text=True)

    assert "Ember Bolt" in html
    assert f'data-remove-binder-card="{ember}"' in html
    # Both finishes show the pool quantities.
    assert _qty_span(ember, 0, 3) in html
    assert _qty_span(ember, 1, 1) in html


def test_remove_from_binder_removes_membership_only(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]
    assert _memberships(db, favorites) == {tide}

    resp = client.post(
        f"/collection_groups/{favorites}/cards/remove",
        json={"card_id": tide},
    )
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    assert _memberships(db, favorites) == set()
    assert _pool_rows(db, tide) == {False: 2}

    # Gone from the binder page, still on My Collection with its quantity.
    binder_html = client.get(f"/collection/{favorites}").get_data(as_text=True)
    assert "Tide Caller" not in binder_html
    my_collection = sample_data.my_collection_id
    pool_html = client.get(f"/collection/{my_collection}").get_data(as_text=True)
    assert "Tide Caller" in pool_html
    assert _qty_span(tide, 0, 2) in pool_html


def test_removing_card_from_every_binder_keeps_it_in_pool(client, db, seed, sample_data):
    first = sample_data.binder_ids["favorites"]
    second = seed.binder("Second")
    tide = sample_data.card_ids["tide"]
    client.post(f"/collection_groups/{second}/cards/add", json={"card_id": tide})

    for gid in (first, second):
        resp = client.post(f"/collection_groups/{gid}/cards/remove", json={"card_id": tide})
        assert resp.get_json()["success"] is True

    assert _memberships(db, first) == set()
    assert _memberships(db, second) == set()
    assert _pool_rows(db, tide) == {False: 2}


def test_removing_card_from_binder_preserves_both_finishes(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    ember = sample_data.card_ids["ember"]
    client.post(f"/collection_groups/{favorites}/cards/add", json={"card_id": ember})

    resp = client.post(f"/collection_groups/{favorites}/cards/remove", json={"card_id": ember})
    assert resp.get_json()["success"] is True
    # Ember's foil and non-foil copies are both still owned in the pool.
    assert _pool_rows(db, ember) == {False: 3, True: 1}


def test_binder_foil_stepper_edits_pool_foil_split(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]
    my_collection = sample_data.my_collection_id

    resp = client.post(
        "/update_collection_quantity",
        json={
            "card_id": tide,
            "quantity": 2,
            "is_foil": True,
            "group_id": favorites,
        },
    )
    assert resp.get_json()["success"] is True
    assert _pool_rows(db, tide) == {False: 2, True: 2}

    binder_html = client.get(f"/collection/{favorites}").get_data(as_text=True)
    assert _qty_span(tide, 1, 2) in binder_html
    pool_html = client.get(f"/collection/{my_collection}").get_data(as_text=True)
    assert _qty_span(tide, 1, 2) in pool_html


def test_remove_from_my_collection_is_rejected(client, db, sample_data):
    my_collection = sample_data.my_collection_id
    tide = sample_data.card_ids["tide"]

    resp = client.post(f"/collection_groups/{my_collection}/cards/remove", json={"card_id": tide})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
    assert _pool_rows(db, tide) == {False: 2}


def test_add_card_to_binder_is_membership_only_no_duplicate_ownership(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    ember = sample_data.card_ids["ember"]
    assert ember not in _memberships(db, favorites)

    resp = client.post(
        f"/collection_groups/{favorites}/cards/add",
        json={"card_id": ember},
    )
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    assert ember in _memberships(db, favorites)
    # Ownership rows unchanged: still one row per finish with the same quantities.
    assert _pool_rows(db, ember) == {False: 3, True: 1}
    rows = db.execute(
        "SELECT COUNT(*) FROM user_collection WHERE card_id = ?", (ember,)
    ).fetchone()[0]
    assert rows == 2
    # The binder displays the pool quantity, not a copied quantity.
    html = client.get(f"/collection/{favorites}").get_data(as_text=True)
    assert _qty_span(ember, 0, 3) in html


def test_add_unowned_card_to_binder_rejected(client, db, seed, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    unowned = seed.card("Unowned Card", set_code="tst", collector_number="99")

    resp = client.post(
        f"/collection_groups/{favorites}/cards/add",
        json={"card_id": unowned},
    )
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
    assert unowned not in _memberships(db, favorites)


def test_binder_stepper_edits_pool_and_is_reflected_everywhere(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]
    my_collection = sample_data.my_collection_id

    resp = client.post(
        "/update_collection_quantity",
        json={
            "card_id": tide,
            "quantity": 5,
            "is_foil": False,
            "group_id": favorites,
        },
    )
    assert resp.get_json()["success"] is True
    assert _pool_rows(db, tide) == {False: 5}

    # Binder page, My Collection page, and the collection header all agree.
    binder_html = client.get(f"/collection/{favorites}").get_data(as_text=True)
    assert _qty_span(tide, 0, 5) in binder_html
    pool_html = client.get(f"/collection/{my_collection}").get_data(as_text=True)
    assert _qty_span(tide, 0, 5) in pool_html

    # Pool: Ember 3+1, Steel 1, Tide 5 = 10 copies, 3 unique.
    collection_html = client.get("/collection").get_data(as_text=True)
    assert stat_boxes(collection_html)["cards · 3 unique"] == "10"


def test_binders_are_hidden_from_menu_and_home_but_shown_on_collection_page(
    client, seed, sample_data
):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]
    second = seed.binder("Second")
    client.post(f"/collection_groups/{second}/cards/add", json={"card_id": tide})

    collection_html = client.get("/collection").get_data(as_text=True)
    # Both binders contain Tide; the pool itself keeps 7 total copies and
    # 3 unique cards — membership never double-counts ownership.
    assert stat_boxes(collection_html)["cards · 3 unique"] == "7"
    assert "Favorites" in collection_html
    assert "Second" in collection_html

    # Binders must not appear in the sidebar or on the Home page.
    for path in ("/", "/collection"):
        html = client.get(path).get_data(as_text=True)
        sidebar = re.search(r'<aside class="mc-sidebar".*?</aside>', html, flags=re.S).group(0)
        assert "Favorites" not in sidebar
        assert "Second" not in sidebar
        assert "mc-binder-link" not in html
        assert "data-spa-binder" not in html
    home_html = client.get("/").get_data(as_text=True)
    assert "mc-home-binder" not in home_html
    assert ">Binders<" not in home_html


def test_card_detail_has_binder_membership_toggles(client, sample_data):
    tide = sample_data.card_ids["tide"]
    favorites = sample_data.binder_ids["favorites"]
    ember = sample_data.card_ids["ember"]

    html = client.get(f"/card/{tide}").get_data(as_text=True)
    assert "Binders" in html
    assert f'data-group-id="{favorites}" checked' in html

    # Ember is owned but not picked into Favorites: toggle exists unchecked.
    html = client.get(f"/card/{ember}").get_data(as_text=True)
    assert f'data-group-id="{favorites}"' in html
    assert f'data-group-id="{favorites}" checked' not in html


def test_create_binder_and_hand_pick_cards_makes_no_duplicate_ownership(client, db, sample_data):
    ember = sample_data.card_ids["ember"]
    steel = sample_data.card_ids["steel"]

    resp = client.post("/collection_groups", data={"name": "Mono Red"})
    assert resp.status_code == 302
    new_group = int(resp.headers["Location"].rstrip("/").rsplit("/", 1)[-1])

    for card_id in (ember, steel):
        add = client.post(
            f"/collection_groups/{new_group}/cards/add",
            json={"card_id": card_id},
        )
        assert add.get_json()["success"] is True

    assert _memberships(db, new_group) == {ember, steel}
    # Hand-picking never adds ownership rows: the pool is exactly what it was.
    assert _pool_rows(db, ember) == {False: 3, True: 1}
    assert _pool_rows(db, steel) == {False: 1}
    assert db.execute("SELECT COUNT(*) FROM user_collection").fetchone()[0] == 4

    html = client.get(f"/collection/{new_group}").get_data(as_text=True)
    assert "Ember Bolt" in html
    assert "Steel Guardian" in html
