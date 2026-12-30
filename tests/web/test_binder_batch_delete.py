"""Collection overhaul ticket 03: select and delete binders in one go.

Seam: the Flask test client; assertions are the JSON answer, the remaining
rows and the rendered page.
"""


def _binder_ids(db):
    return {row[0] for row in db.execute("SELECT id FROM collection_groups")}


def _pool(db):
    rows = db.execute("SELECT card_id, is_foil, quantity FROM user_collection")
    return sorted(tuple(row) for row in rows)


def test_batch_delete_removes_the_listed_binders_only(client, db, seed, sample_data):
    favorites = sample_data.binder_ids["favorites"]
    second = seed.binder("Second")
    keep = seed.binder("Keep")
    pool_before = _pool(db)

    resp = client.post("/collection_groups/delete", json={"group_ids": [favorites, second]})

    assert resp.status_code == 200
    assert resp.get_json() == {"success": True, "deleted": 2, "message": "Deleted 2 binders"}
    remaining = _binder_ids(db)
    assert favorites not in remaining and second not in remaining
    assert keep in remaining
    # Membership rows go with the binders; ownership stays.
    assert (
        db.execute(
            "SELECT COUNT(*) FROM binder_cards WHERE group_id IN (?, ?)", (favorites, second)
        ).fetchone()[0]
        == 0
    )
    assert _pool(db) == pool_before


def test_batch_delete_skips_my_collection_missing_and_foreign_binders(
    client, db, seed, sample_data
):
    favorites = sample_data.binder_ids["favorites"]
    other = seed.user("other")
    foreign = seed.binder("Theirs", owner=other)

    resp = client.post(
        "/collection_groups/delete",
        json={"group_ids": [sample_data.my_collection_id, foreign, 99999, favorites, favorites]},
    )

    assert resp.status_code == 200
    assert resp.get_json()["deleted"] == 1
    remaining = _binder_ids(db)
    assert sample_data.my_collection_id in remaining
    assert foreign in remaining
    assert favorites not in remaining


def test_batch_delete_rejects_bad_input(client, sample_data):
    for body in (
        {},
        {"group_ids": []},
        {"group_ids": ["1"]},
        {"group_ids": "1"},
        {"group_ids": list(range(1, 1002))},
    ):
        resp = client.post("/collection_groups/delete", json=body)
        assert resp.status_code == 400, body
        assert resp.get_json()["success"] is False


def test_batch_delete_needs_a_csrf_token(raw_client, sample_data):
    resp = raw_client.post(
        "/collection_groups/delete", json={"group_ids": [sample_data.binder_ids["favorites"]]}
    )
    assert resp.status_code in (400, 403)


def test_batch_delete_is_post_only(client, sample_data):
    assert client.get("/collection_groups/delete").status_code == 405


def test_collection_page_offers_select_mode_and_confirmation(client, sample_data):
    html = client.get("/collection").get_data(as_text=True)
    favorites = sample_data.binder_ids["favorites"]

    assert 'data-action="toggle-binder-select"' in html
    # Only the delete button, hidden until select mode, with the count in its text.
    assert 'id="binderSelectBar"' not in html
    assert 'id="binderDeleteButton" hidden disabled>Delete 0 binders<' in html
    assert 'data-action="confirm-delete-binders"' in html
    assert f'data-binder-id="{favorites}"' in html
    assert 'id="deleteBindersModal"' in html
    assert "Your cards stay in My Collection." in html


def test_no_select_button_without_binders(client, db, sample_data):
    db.execute("DELETE FROM collection_groups WHERE id = ?", (sample_data.binder_ids["favorites"],))
    db.commit()

    html = client.get("/collection").get_data(as_text=True)

    assert 'data-action="toggle-binder-select"' not in html
