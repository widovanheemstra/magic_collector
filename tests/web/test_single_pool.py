"""Ticket 04: single-pool collection storage and migration.

Seam: the Flask test client for collection routes (the one-time fold of the old
grouped schema was dropped with init_db(); see ticket 12). Assertions are external behavior:
resulting database rows, rendered page content, and JSON payloads.
"""

from contextlib import closing

from conftest import connect, stat_boxes


def _pool_rows(card_id):
    with closing(connect()) as conn:
        return {
            bool(is_foil): qty
            for is_foil, qty in conn.execute(
                "SELECT is_foil, quantity FROM user_collection WHERE card_id = ?",
                (card_id,),
            )
        }


def test_bulk_add_to_binder_writes_pool_and_membership_without_duplicate_ownership(
    client, db, sample_data
):
    ember = sample_data.card_ids["ember"]
    favorites = sample_data.binder_ids["favorites"]

    resp = client.post(
        "/bulk_add",
        json={
            "group_id": favorites,
            "cards": [{"card_id": ember, "quantity": 2, "is_foil": False}],
        },
    )

    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    # Ember had 3 non-foil in the pool; adding 2 makes one pool row of 5.
    rows = db.execute(
        "SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = 0",
        (ember,),
    ).fetchall()
    assert [r["quantity"] for r in rows] == [5]
    # The chosen binder gains membership (the card itself is stored once).
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (favorites, ember),
        ).fetchone()
        is not None
    )


def test_add_set_to_collection_writes_pool_and_creates_no_set_group(client, db, seed):
    tst = seed.set("tst", "Test Set")
    ember = seed.card("Ember Bolt", set_code=tst, collector_number="1")
    steel = seed.card("Steel Guardian", set_code=tst, collector_number="2")

    resp = client.post("/add_set_to_collection/tst")
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    for card_id in (ember, steel):
        assert _pool_rows(card_id) == {False: 1}
    assert (
        db.execute("SELECT COUNT(*) FROM collection_groups WHERE set_code = ?", (tst,)).fetchone()[
            0
        ]
        == 0
    )

    # Idempotent: a second add leaves existing pool copies alone.
    client.post("/add_set_to_collection/tst")
    for card_id in (ember, steel):
        assert _pool_rows(card_id) == {False: 1}


def test_sets_covered_list_is_derived_from_the_pool(client, seed):
    tst = seed.set("tst", "Test Set")
    seed.set("xyz", "Other Set")
    ember = seed.card("Ember Bolt", set_code=tst)
    seed.card("Tide Caller", set_code="xyz")
    seed.quantity(ember, 1)

    html = client.get("/collection").get_data(as_text=True)

    assert "Test Set" in html
    assert "Other Set" not in html


def test_collection_totals_and_value_come_from_the_pool_only(client, sample_data):
    html = client.get("/collection").get_data(as_text=True)
    # Pool: Ember 3 non-foil ($0.25) + 1 foil ($1.00), Steel 1 ($3.00),
    # Tide 2 ($1.50) = 7 copies, 3 unique, $7.75 total.
    stats = stat_boxes(html)
    assert stats["cards · 3 unique"] == "7"
    assert stats["Collection value"] == "$7.75"


def test_binder_page_shows_pool_quantity(client, seed, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]
    # Tide is a Favorites member and already has 2 pool copies from sample_data;
    # add one more to the pool elsewhere and the binder must show the pool total.
    seed.quantity(tide, 1)

    html = client.get(f"/collection/{favorites}").get_data(as_text=True)

    assert "Tide Caller" in html
    assert ">3<" in html


def test_update_quantity_from_binder_edits_pool(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]
    steel = sample_data.card_ids["steel"]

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
    assert _pool_rows(tide) == {False: 5}

    # Quantity edits change ownership only; they never add binder membership.
    client.post(
        "/update_collection_quantity",
        json={
            "card_id": steel,
            "quantity": 5,
            "is_foil": False,
            "group_id": favorites,
        },
    )
    assert _pool_rows(steel) == {False: 5}
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (favorites, steel),
        ).fetchone()
        is None
    )
    # A card with both finishes still keeps its binder membership when one
    # finish reaches zero; only clearing the last copies removes everything.
    ember = sample_data.card_ids["ember"]
    favorites = sample_data.binder_ids["favorites"]
    client.post(f"/collection_groups/{favorites}/cards/add", json={"card_id": ember})
    client.post(
        "/update_collection_quantity",
        json={
            "card_id": ember,
            "quantity": 0,
            "is_foil": False,
            "group_id": favorites,
        },
    )
    assert _pool_rows(ember) == {True: 1}
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (favorites, ember),
        ).fetchone()
        is not None
    )
    client.post(
        "/update_collection_quantity",
        json={
            "card_id": ember,
            "quantity": 0,
            "is_foil": True,
            "group_id": favorites,
        },
    )
    assert _pool_rows(ember) == {}
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (favorites, ember),
        ).fetchone()
        is None
    )
    # Reducing a member's last copies to zero removes the card completely,
    # including its binder memberships.
    client.post(
        "/update_collection_quantity",
        json={
            "card_id": tide,
            "quantity": 0,
            "is_foil": False,
            "group_id": favorites,
        },
    )
    assert _pool_rows(tide) == {}
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (favorites, tide),
        ).fetchone()
        is None
    )


def test_add_to_collection_from_card_detail_with_binder_increments_pool(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    ember = sample_data.card_ids["ember"]

    resp = client.post(
        "/add_to_collection",
        json={
            "card_id": ember,
            "quantity": 1,
            "is_foil": False,
            "group_id": favorites,
        },
    )
    assert resp.get_json()["success"] is True
    assert resp.get_json()["non_foil_qty"] == 4

    # Incremented (not overwritten) in the pool, and added to binder membership.
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert (
        db.execute(
            "SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?",
            (favorites, ember),
        ).fetchone()
        is not None
    )


def test_deleting_binder_keeps_pool_ownership(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    tide = sample_data.card_ids["tide"]

    resp = client.post(f"/collection_groups/{favorites}/delete")
    assert resp.get_json()["success"] is True

    assert _pool_rows(tide) == {False: 2}
    assert (
        db.execute("SELECT COUNT(*) FROM binder_cards WHERE group_id = ?", (favorites,)).fetchone()[
            0
        ]
        == 0
    )


def test_adding_deck_to_collection_writes_pool_and_binder_membership(client, db, sample_data):
    ember = sample_data.card_ids["ember"]
    tide = sample_data.card_ids["tide"]
    steel = sample_data.card_ids["steel"]
    deck_id = sample_data.deck_id

    resp = client.post(f"/deck/{deck_id}/add_to_collection")
    assert resp.get_json()["success"] is True

    # Pool holds at least the deck's counts without inflating copies already owned:
    # Ember 3 non-foil -> 4 (deck needs 4), 1 foil unchanged; Tide 2 stays 2;
    # Steel 1 stays 1.
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert _pool_rows(tide) == {False: 2}
    assert _pool_rows(steel) == {False: 1}
    group_id = resp.get_json()["group_id"]
    member_card_ids = {
        r[0] for r in db.execute("SELECT card_id FROM binder_cards WHERE group_id = ?", (group_id,))
    }
    assert {ember, tide, steel}.issubset(member_card_ids)

    # Re-adding the same deck does not double-count ownership.
    resp = client.post(f"/deck/{deck_id}/add_to_collection")
    assert resp.get_json()["success"] is True
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert _pool_rows(tide) == {False: 2}


def test_clear_collection_clears_pool_and_binder_membership(client, db, sample_data):
    favorites = sample_data.binder_ids["favorites"]

    resp = client.post("/clear_collection")
    assert resp.get_json()["success"] is True

    assert db.execute("SELECT COUNT(*) FROM user_collection").fetchone()[0] == 0
    assert (
        db.execute("SELECT COUNT(*) FROM binder_cards WHERE group_id = ?", (favorites,)).fetchone()[
            0
        ]
        == 0
    )
