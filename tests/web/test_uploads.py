"""Ticket 23: tile uploads are checked images, stored outside the code tree and served safely."""

import io
import os

import pytest
from PIL import Image

from magic_collector.services import upload_move
from magic_collector.storage import uploads

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def image_bytes(fmt="PNG", size=(8, 8), **save):
    out = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(out, fmt, **save)
    return out.getvalue()


def jpeg_with_exif():
    image = Image.new("RGB", (8, 8))
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


def _binder(client, data, name="Tiles"):
    return client.post(
        "/collection_groups",
        data={"name": name, "image_file": (io.BytesIO(data[1]), data[0])},
        content_type="multipart/form-data",
    )


UPLOAD_DIR = ""


@pytest.fixture(autouse=True)
def _upload_root(upload_dir):
    global UPLOAD_DIR
    UPLOAD_DIR = upload_dir


def _stored_files():
    found = []
    for root, _dirs, files in os.walk(UPLOAD_DIR):
        found += [os.path.join(root, f) for f in files]
    return found


def test_a_valid_png_is_stored_outside_static_and_served_safely(client, db):
    resp = _binder(client, ("tile.png", image_bytes()))
    assert resp.status_code == 302
    url = db.execute("SELECT image_url FROM collection_groups WHERE name='Tiles'").fetchone()[0]
    assert url.startswith("/uploads/binders/binder-") and url.endswith(".png")
    assert [os.path.basename(p) for p in _stored_files()] == [url.rsplit("/", 1)[1]]
    served = client.get(url)
    assert served.status_code == 200
    assert served.headers["Content-Type"] == "image/png"
    assert served.headers["X-Content-Type-Options"] == "nosniff"
    assert Image.open(io.BytesIO(served.data)).format == "PNG"


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("evil.svg", SVG),
        ("evil.png", SVG),  # SVG content behind an image extension
        ("notes.png", b"just some text"),
        ("tile.bmp", image_bytes("BMP")),  # a real image, but not an accepted format
        ("tile.png", image_bytes("TIFF")),  # TIFF is never decoded (Pillow CVE-2026-137940)
    ],
)
def test_files_that_are_not_accepted_images_are_refused(client, db, filename, data):
    resp = _binder(client, (filename, data))
    assert resp.status_code == 302
    assert db.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0] == 1
    assert _stored_files() == []
    page = client.get(resp.headers["Location"]).get_data(as_text=True)
    assert "Image not saved" in page


def test_an_image_too_large_in_pixels_is_refused(client, db):
    _binder(client, ("wide.png", image_bytes(size=(5000, 4))))
    assert db.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0] == 1


def test_an_oversize_request_answers_413(client):
    resp = _binder(client, ("big.png", b"\0" * (6 * 1024 * 1024)))
    assert resp.status_code == 413


def test_metadata_is_stripped_by_re_encoding():
    prepared = uploads.prepare_image(io.BytesIO(jpeg_with_exif()))
    assert prepared.extension == "jpg"
    assert not Image.open(io.BytesIO(prepared.data)).getexif()


def test_an_animated_gif_keeps_its_frames():
    frames = [Image.new("RGB", (4, 4), color) for color in ("red", "green", "blue")]
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=50)
    prepared = uploads.prepare_image(io.BytesIO(out.getvalue()))
    assert Image.open(io.BytesIO(prepared.data)).n_frames == 3


def test_a_new_upload_replaces_the_old_file(client, db, sample_data):
    group_id = sample_data.binder_ids["favorites"]
    for _ in range(2):
        client.post(
            f"/collection_groups/{group_id}/update",
            data={"name": "Favorites", "image_file": (io.BytesIO(image_bytes()), "t.png")},
            content_type="multipart/form-data",
        )
    url = db.execute("SELECT image_url FROM collection_groups WHERE id=?", (group_id,)).fetchone()[
        0
    ]
    assert [os.path.basename(p) for p in _stored_files()] == [url.rsplit("/", 1)[1]]


def test_a_refused_deck_image_saves_nothing(client, db):
    resp = client.post(
        "/update_deck",
        data={"name": "New deck", "main_deck_text": "", "image_file": (io.BytesIO(SVG), "x.svg")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400 and "Image not saved" in resp.get_json()["message"]
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0
    assert _stored_files() == []


def test_a_failed_deck_save_leaves_no_orphan_file(client, db):
    resp = client.post(
        "/update_deck",
        data={"name": "D", "header_only": "1", "image_file": (io.BytesIO(image_bytes()), "t.png")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert _stored_files() == []


def test_a_deck_upload_becomes_the_cover(client, db):
    resp = client.post(
        "/update_deck",
        data={
            "name": "D",
            "main_deck_text": "",
            "image_file": (io.BytesIO(image_bytes()), "t.png"),
        },
        content_type="multipart/form-data",
    )
    deck_id = resp.get_json()["deck_id"]
    url = db.execute("SELECT image_url FROM decks WHERE id=?", (deck_id,)).fetchone()[0]
    assert url.startswith(f"/uploads/decks/deck-{deck_id}-")
    assert client.get(url).status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/uploads/binders/../../secret_key",
        "/uploads/binders/evil.svg",
        "/uploads/other/binder-1-0123456789abcdef.png",
        "/uploads/binders/binder-1-0123456789abcdef.png",  # well-formed but not stored
    ],
)
def test_only_stored_uploads_are_served(client, path):
    assert client.get(path).status_code == 404


def test_old_static_uploads_are_moved_and_svgs_cleared(tmp_path, session, db, seed):
    static = tmp_path / "static"
    (static / "group_images").mkdir(parents=True)
    (static / "deck_images").mkdir()
    (static / "group_images" / "mine-1.png").write_bytes(image_bytes())
    (static / "deck_images" / "evil-1.svg").write_bytes(SVG)
    db.execute(
        "INSERT INTO collection_groups (name, image_url, owner_id) "
        "VALUES ('Old', '/static/group_images/mine-1.png', 1)"
    )
    db.execute(
        "INSERT INTO collection_groups (name, image_url, owner_id) "
        "VALUES ('Gone', '/static/group_images/missing.png', 1)"
    )
    db.execute(
        "INSERT INTO decks (name, image_url, owner_id) VALUES ('Evil', '/static/deck_images/evil-1.svg', 1)"
    )
    db.commit()

    report = upload_move.move_static_uploads(session, str(static), UPLOAD_DIR)
    session.commit()

    assert report.moved == 1 and len(report.refused) == 2
    rows = dict(db.execute("SELECT name, image_url FROM collection_groups").fetchall())
    assert rows["Old"].startswith("/uploads/binders/") and rows["Gone"] is None
    assert db.execute("SELECT image_url FROM decks").fetchone()[0] is None
    assert (static / "deck_images" / "evil-1.svg").exists()  # nothing deleted
    again = upload_move.move_static_uploads(session, str(static), UPLOAD_DIR)
    assert again.moved == 0 and again.refused == []


def test_cli_move_uploads_reports_what_it_did(monkeypatch, capsys):
    from conftest import _SETTINGS

    from magic_collector import cli

    monkeypatch.setattr(cli, "Settings", lambda: _SETTINGS)
    assert cli.main(["move-uploads"]) == 0
    assert "Moved 0 upload(s)" in capsys.readouterr().out
