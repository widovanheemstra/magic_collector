"""Card image integrity (Scryfall terms C8/C9): never crop a full card, credit art crops."""

import re

import pytest
from conftest import builder_view

CARD_ID = "0a1b2c3d-1111-4222-8333-444455556666"
ART = f"https://cards.scryfall.io/art_crop/front/0/a/{CARD_ID}.jpg?1700000000"
NORMAL = f"https://cards.scryfall.io/normal/front/0/a/{CARD_ID}.jpg?1700000000"
CREDIT = "Illustrated by Rebecca Guay · © Wizards of the Coast"


@pytest.fixture
def art_card(seed):
    seed.set()
    seed.card(
        "Pearled Unicorn",
        id=CARD_ID,
        artist="Rebecca Guay",
        image_uris={"art_crop": ART, "normal": NORMAL},
    )
    seed.quantity(CARD_ID, 1)
    return CARD_ID


def test_deck_from_selection_remembers_card_and_credits_artist(client, db, art_card):
    resp = client.post("/api/selection/deck", json={"card_ids": [art_card], "new_name": "Unicorns"})
    assert resp.get_json()["success"] is True
    deck = db.execute(
        "SELECT id, image_url, image_card_id FROM decks WHERE name = 'Unicorns'"
    ).fetchone()
    assert deck["image_url"] == ART and deck["image_card_id"] == CARD_ID

    assert CREDIT in client.get("/decks").get_data(as_text=True)
    assert builder_view(client, deck["id"])["cover"]["credit"] == CREDIT


def test_binder_with_card_tile_credits_artist(client, db, art_card):
    client.post("/collection_groups", data={"name": "Angels", "image_url": ART})
    row = db.execute(
        "SELECT id, image_card_id FROM collection_groups WHERE name = 'Angels'"
    ).fetchone()
    assert row["image_card_id"] == CARD_ID

    assert CREDIT in client.get(f"/collection/{row['id']}").get_data(as_text=True)
    assert CREDIT in client.get("/collection").get_data(as_text=True)


# A non-card image on this site (an upload). Other hosts are refused (ticket 26: strict CSP).
UPLOADED = "/uploads/binders/binder-1-0123456789abcdef.png"


def _own_upload(db, seed):
    """Give the test user a binder that already uses UPLOADED, so the URL is theirs."""
    gid = seed.binder("Uploaded")
    db.execute("UPDATE collection_groups SET image_url = ? WHERE id = ?", (UPLOADED, gid))
    db.commit()


def test_uploaded_or_external_image_has_no_card_and_no_credit(client, db, seed, art_card):
    _own_upload(db, seed)
    client.post("/collection_groups", data={"name": "Mine", "image_url": UPLOADED})
    row = db.execute(
        "SELECT id, image_card_id FROM collection_groups WHERE name = 'Mine'"
    ).fetchone()
    assert row["image_card_id"] is None
    html = client.get(f"/collection/{row['id']}").get_data(as_text=True)
    assert "Illustrated by" not in html


def test_changing_a_binder_image_to_a_non_card_url_forgets_the_card(client, db, seed, art_card):
    _own_upload(db, seed)
    client.post("/collection_groups", data={"name": "Angels", "image_url": ART})
    gid = db.execute("SELECT id FROM collection_groups WHERE name = 'Angels'").fetchone()["id"]
    client.post(
        f"/collection_groups/{gid}/update",
        data={"name": "Angels", "image_url": UPLOADED},
    )
    assert (
        db.execute("SELECT image_card_id FROM collection_groups WHERE id = ?", (gid,)).fetchone()[0]
        is None
    )


def test_full_card_tile_image_is_scaled_not_cropped(client, db, art_card):
    client.post("/collection_groups", data={"name": "Full", "image_url": NORMAL})
    gid = db.execute("SELECT id FROM collection_groups WHERE name = 'Full'").fetchone()["id"]
    assert "mc-head-cover-card" in client.get(f"/collection/{gid}").get_data(as_text=True)
    assert "mc-cover-contain" in client.get("/collection").get_data(as_text=True)


# Selectors whose image is a whole card; cropping them hides the artist/copyright line.
FULL_CARD_SELECTORS = [
    ".mc-img-card",
    ".mc-db-preview-img",
    ".mc-hover-pop img",
    ".mc-recent-card img",
    ".mc-adv-card-img",
    ".mc-db-result-img",
    ".mc-head-cover-card",
]


def test_full_card_image_selectors_never_use_object_fit_cover(client):
    css = client.get("/static/css/app.css").get_data(as_text=True)
    for selector in FULL_CARD_SELECTORS:
        rules = re.findall(re.escape(selector) + r"\s*\{[^}]*\}", css)
        assert rules, f"{selector} not found"
        assert not any("object-fit: cover" in rule for rule in rules), selector


def test_full_card_tile_contain_rule_beats_the_cover_rule(client):
    css = client.get("/static/css/app.css").get_data(as_text=True)
    assert ".mc-binder-cover.mc-cover-contain, .mc-deck-cover.mc-cover-contain" in css


def test_art_crop_tile_without_a_known_artist_still_credits_wizards(client, db, seed):
    seed.set()
    unknown = "0a1b2c3d-9999-4222-8333-444455556666"
    art = f"https://cards.scryfall.io/art_crop/front/0/a/{unknown}.jpg?1"
    client.post("/collection_groups", data={"name": "Orphan", "image_url": art})
    gid = db.execute("SELECT id FROM collection_groups WHERE name = 'Orphan'").fetchone()["id"]
    html = client.get(f"/collection/{gid}").get_data(as_text=True)
    assert "© Wizards of the Coast" in html and "Illustrated by" not in html


def test_an_image_url_on_another_host_is_refused(client, db):
    resp = client.post(
        "/collection_groups", data={"name": "Ext", "image_url": "https://example.com/a.png"}
    )
    assert db.execute("SELECT COUNT(*) FROM collection_groups WHERE name='Ext'").fetchone()[0] == 0
    page = client.get(resp.headers["Location"]).get_data(as_text=True)
    assert "Invalid image_url" in page and "cards.scryfall.io" in page
