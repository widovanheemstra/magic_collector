"""Tile uploads are private to their owner, and their files go when no row uses them."""

import io
import os

import pytest
from PIL import Image

OTHER_USER = "intruder"
REFUSED = "Invalid image_url: must be a Scryfall card image"


def image_bytes():
    out = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 30, 30)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture(autouse=True)
def _empty_upload_dir(upload_dir):
    """Start every test with an empty upload folder (the fixture empties it)."""
    return upload_dir


def stored_names(upload_dir):
    return sorted(name for _root, _dirs, files in os.walk(upload_dir) for name in files)


def only_file_is(upload_dir, url):
    """True when the file behind ``url`` is the only stored upload."""
    return stored_names(upload_dir) == [url.rsplit("/", 1)[1]]


def upload_binder(client, db, name="Mine"):
    """Create a binder of the signed-in user with an uploaded tile; returns (id, url)."""
    resp = client.post(
        "/collection_groups",
        data={"name": name, "image_file": (io.BytesIO(image_bytes()), "t.png")},
        content_type="multipart/form-data",
    )
    group_id = int(resp.headers["Location"].rsplit("/", 1)[1])
    return group_id, binder_image(db, group_id)


def binder_image(db, group_id):
    return db.execute("SELECT image_url FROM collection_groups WHERE id=?", (group_id,)).fetchone()[
        0
    ]


@pytest.fixture
def stolen_url(client, db, seed):
    """An upload of the test user, and the client switched to another user."""
    _group_id, url = upload_binder(client, db)
    client.login_as(seed.user(OTHER_USER))
    return url


# --- Problem 1: another user's upload cannot be claimed ------------------------------


def test_another_users_upload_is_refused_on_a_new_binder(client, db, stolen_url):
    resp = client.post("/collection_groups", data={"name": "Stolen", "image_url": stolen_url})
    assert resp.status_code == 302
    assert REFUSED in client.get(resp.headers["Location"]).get_data(as_text=True)
    assert (
        db.execute("SELECT COUNT(*) FROM collection_groups WHERE name='Stolen'").fetchone()[0] == 0
    )
    assert client.get(stolen_url).status_code == 404


def test_another_users_upload_is_refused_on_a_binder_update(client, db, seed, stolen_url):
    group_id = seed.binder(
        "Theirs",
        owner=db.execute("SELECT id FROM users WHERE username=?", (OTHER_USER,)).fetchone()[0],
    )
    resp = client.post(
        f"/collection_groups/{group_id}/update", data={"name": "Renamed", "image_url": stolen_url}
    )
    assert REFUSED in client.get(resp.headers["Location"]).get_data(as_text=True)
    row = db.execute(
        "SELECT name, image_url FROM collection_groups WHERE id=?", (group_id,)
    ).fetchone()
    assert tuple(row) == ("Theirs", None)
    assert client.get(stolen_url).status_code == 404


def test_an_upload_url_that_does_not_exist_gets_the_same_error(client, db, stolen_url):
    missing = stolen_url.rsplit("-", 1)[0] + "-0123456789abcdef.png"

    def flashes(url):
        resp = client.post("/collection_groups", data={"name": "A", "image_url": url})
        page = client.get(resp.headers["Location"]).get_data(as_text=True)
        return [line.strip() for line in page.splitlines() if "Invalid image_url" in line]

    refused = flashes(stolen_url)
    assert refused and flashes(missing) == refused


def test_resaving_your_binder_with_its_upload_url_keeps_the_image(client, db):
    group_id, url = upload_binder(client, db)
    resp = client.post(
        f"/collection_groups/{group_id}/update", data={"name": "Renamed", "image_url": url}
    )
    assert "Invalid image_url" not in client.get(resp.headers["Location"]).get_data(as_text=True)
    assert binder_image(db, group_id) == url
    assert client.get(url).status_code == 200


def test_your_own_upload_can_be_reused_on_another_binder(client, db, seed):
    _group_id, url = upload_binder(client, db)
    other_id = seed.binder("Second")
    client.post(f"/collection_groups/{other_id}/update", data={"name": "Second", "image_url": url})
    created = client.post("/collection_groups", data={"name": "Third", "image_url": url})
    third_id = int(created.headers["Location"].rsplit("/", 1)[1])
    assert binder_image(db, other_id) == url
    assert binder_image(db, third_id) == url
    assert client.get(url).status_code == 200


@pytest.mark.parametrize(
    "url",
    ["https://cards.scryfall.io/art_crop/front/1/2/12345678-1234-1234-1234-123456789abc.jpg", ""],
)
def test_scryfall_and_empty_urls_are_still_accepted(client, db, seed, url):
    group_id = seed.binder("Plain")
    client.post(f"/collection_groups/{group_id}/update", data={"name": "Plain", "image_url": url})
    assert binder_image(db, group_id) == (url or None)


# --- Problem 2: a file goes when no row uses it any more -----------------------------


def test_deleting_a_binder_removes_its_upload(client, db, upload_dir):
    group_id, _url = upload_binder(client, db)
    assert client.post(f"/collection_groups/{group_id}/delete").get_json()["success"]
    assert stored_names(upload_dir) == []


def upload_deck(client, db, name="Deck"):
    """Create a deck of the signed-in user with an uploaded cover; returns (id, url)."""
    resp = client.post(
        "/update_deck",
        data={
            "name": name,
            "main_deck_text": "",
            "image_file": (io.BytesIO(image_bytes()), "t.png"),
        },
        content_type="multipart/form-data",
    )
    deck_id = resp.get_json()["deck_id"]
    return deck_id, db.execute("SELECT image_url FROM decks WHERE id=?", (deck_id,)).fetchone()[0]


def test_deleting_binders_in_batch_removes_their_uploads(client, db, upload_dir):
    first, _ = upload_binder(client, db, "One")
    second, _ = upload_binder(client, db, "Two")
    resp = client.post("/collection_groups/delete", json={"group_ids": [first, second]})
    assert resp.get_json()["deleted"] == 2
    assert stored_names(upload_dir) == []


def test_deleting_a_deck_removes_its_upload(client, db, upload_dir):
    deck_id, _ = upload_deck(client, db)
    assert client.post("/delete_deck", json={"deck_id": deck_id}).get_json()["success"]
    assert stored_names(upload_dir) == []


def test_deleting_all_decks_removes_their_uploads(client, db, upload_dir):
    upload_deck(client, db, "One")
    upload_deck(client, db, "Two")
    assert client.post("/delete_all_decks").get_json()["success"]
    assert stored_names(upload_dir) == []


def test_a_shared_upload_stays_until_the_last_row_goes(client, db, seed, upload_dir):
    group_id, url = upload_binder(client, db)
    second = seed.binder("Second")
    client.post(f"/collection_groups/{second}/update", data={"name": "Second", "image_url": url})
    deck_id = seed.deck("Shared")
    db.execute("UPDATE decks SET image_url=? WHERE id=?", (url, deck_id))
    db.commit()

    client.post(f"/collection_groups/{group_id}/delete")
    client.post("/collection_groups/delete", json={"group_ids": [second]})
    assert client.get(url).status_code == 200
    client.post("/delete_deck", json={"deck_id": deck_id})
    assert stored_names(upload_dir) == []


def test_another_users_row_from_before_the_fix_keeps_the_file(client, db, seed, upload_dir):
    group_id, url = upload_binder(client, db)
    other = seed.user(OTHER_USER)
    theirs = seed.binder("Theirs", owner=other)
    db.execute("UPDATE collection_groups SET image_url=? WHERE id=?", (url, theirs))
    db.commit()

    client.post(f"/collection_groups/{group_id}/delete")
    assert only_file_is(upload_dir, url)


def test_deleting_someone_elses_binder_keeps_its_file(client, db, seed, upload_dir):
    group_id, url = upload_binder(client, db)
    client.login_as(seed.user(OTHER_USER))
    client.post(f"/collection_groups/{group_id}/delete")
    client.post("/collection_groups/delete", json={"group_ids": [group_id]})
    assert binder_image(db, group_id) == url
    assert only_file_is(upload_dir, url)


def test_a_failed_delete_keeps_the_file(client, db, upload_dir, monkeypatch):
    from magic_collector.repositories import collection as collection_repo

    group_id, url = upload_binder(client, db)
    delete_group = collection_repo.delete_group

    def delete_then_fail(*args, **kwargs):
        delete_group(*args, **kwargs)
        raise RuntimeError("database gone")

    monkeypatch.setattr(collection_repo, "delete_group", delete_then_fail)
    assert client.post(f"/collection_groups/{group_id}/delete").status_code == 500
    assert binder_image(db, group_id) == url
    assert only_file_is(upload_dir, url)


def test_a_file_that_cannot_be_removed_does_not_change_the_answer(
    client, db, upload_dir, monkeypatch, caplog
):
    from magic_collector.storage import uploads

    group_id, _url = upload_binder(client, db)

    def refuse(_path):
        raise PermissionError("read-only disk")

    monkeypatch.setattr(uploads.os, "remove", refuse)
    resp = client.post(f"/collection_groups/{group_id}/delete")
    assert resp.status_code == 200 and resp.get_json()["success"]
    assert (
        db.execute("SELECT COUNT(*) FROM collection_groups WHERE id=?", (group_id,)).fetchone()[0]
        == 0
    )
    assert "Could not delete released upload" in caplog.text
