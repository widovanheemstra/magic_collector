"""Per-user data (ticket 29): one user can never read, change or delete another's.

The canonical ``sample_data`` world belongs to the test user. A second user
(``intruder``) signs in and aims every owned route at those ids. Each attempt
must get exactly the answer an id that does not exist gets (so ids do not
leak; never 403) and leave the data unchanged.
"""

import pytest
from conftest import TEST_USER_ID

OWNED_TABLES = ("user_collection", "collection_groups", "binder_cards", "decks", "deck_cards")


def _snapshot(db):
    return {t: db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall() for t in OWNED_TABLES}  # noqa: S608


@pytest.fixture
def intruder(client, seed, sample_data):
    """The client, signed in as a second user who owns nothing."""
    return client.login_as(seed.user("intruder"))


def _attacks(data):
    binder = data.binder_ids["favorites"]
    pool = data.my_collection_id
    deck = data.deck_id
    card = data.card_ids["ember"]
    json_post = {"headers": {"Accept": "application/json"}}
    return [
        ("GET", f"/collection/{binder}", {}),
        ("GET", f"/collection/{pool}", {}),
        ("POST", f"/collection/{binder}/make_deck", {}),
        ("POST", f"/collection_groups/{binder}/cards/add", {"json": {"card_id": card}}),
        ("POST", f"/collection_groups/{binder}/cards/remove", {"json": {"card_id": card}}),
        ("POST", f"/collection_groups/{binder}/update", {"data": {"name": "pwned"}}),
        ("POST", f"/collection_groups/{binder}/delete", json_post),
        ("POST", "/collection_groups/delete", {"json": {"group_ids": [binder, pool]}}),
        (
            "POST",
            "/add_to_collection",
            {"json": {"card_id": card, "quantity": 1, "group_id": binder}},
        ),
        (
            "POST",
            "/update_collection_quantity",
            {"json": {"card_id": card, "quantity": 0, "group_id": binder}},
        ),
        ("POST", "/bulk_add", {"json": {"group_id": binder, "cards": []}}),
        ("GET", f"/deck/{deck}", {}),
        ("GET", f"/api/deck/{deck}/warnings", {}),
        ("POST", f"/deck/{deck}/clear", json_post),
        ("POST", f"/deck/{deck}/cards", {"json": {"name": "Ember Bolt", "quantity": 0}}),
        ("POST", f"/deck/{deck}/add_to_collection", json_post),
        ("POST", f"/api/deck/{deck}/rename", {"json": {"name": "pwned"}}),
        ("POST", f"/deck/{deck}/cover", {"json": {"name": "Ember Bolt"}}),
        ("POST", f"/deck/{deck}/commander", {"json": {"name": "Ember Bolt"}}),
        ("POST", "/delete_deck", {"json": {"deck_id": deck}}),
        ("POST", "/update_deck", {"data": {"deck_id": deck, "name": "pwned", "header_only": "1"}}),
        ("POST", "/api/selection/binder", {"json": {"card_ids": [card], "binder_id": binder}}),
        ("POST", "/api/selection/deck", {"json": {"card_ids": [card], "deck_id": deck}}),
    ]


class _Missing:
    """Ids that exist for nobody."""

    binder_ids = {"favorites": 999_999}
    my_collection_id = 999_998
    deck_id = 999_997

    def __init__(self, data):
        self.card_ids = data.card_ids


def _answer(response):
    body = response.get_json(silent=True)
    return response.status_code, response.headers.get("Location"), body


class _Placeholder:
    binder_ids = {"favorites": "<binder>"}
    my_collection_id = "<my-collection>"
    deck_id = "<deck>"
    card_ids = {"ember": "<card>"}


ATTACK_IDS = [f"{method} {url}" for method, url, _ in _attacks(_Placeholder)]


@pytest.mark.parametrize("index", range(len(ATTACK_IDS)), ids=ATTACK_IDS)
def test_another_users_data_looks_missing_and_is_unchanged(index, intruder, sample_data, db):
    method, url, kwargs = _attacks(sample_data)[index]
    if method == "POST" and url in ("/add_to_collection", "/api/selection/binder"):
        # Give the intruder a copy of the card, so only the foreign target is at fault.
        db.execute(
            "INSERT INTO user_collection (card_id, quantity, is_foil, owner_id) "
            "SELECT ?, 1, 0, id FROM users WHERE username = 'intruder'",
            (sample_data.card_ids["ember"],),
        )
        db.commit()
    before = _snapshot(db)
    foreign = _answer(intruder.open(url, method=method, **kwargs))
    assert _snapshot(db) == before
    m_method, m_url, m_kwargs = _attacks(_Missing(sample_data))[index]
    missing = _answer(intruder.open(m_url, method=m_method, **m_kwargs))
    assert foreign == missing
    assert foreign[0] in (200, 302, 404), foreign


def test_pages_and_totals_show_only_your_own_data(intruder, client, sample_data):
    collection = intruder.get("/collection").get_data(as_text=True)
    assert "Favorites" not in collection
    assert "Test Burn" not in intruder.get("/decks").get_data(as_text=True)
    cards = intruder.get("/collection/owned").get_data(as_text=True)
    assert "Ember Bolt" not in cards
    detail = intruder.get(f"/card/{sample_data.card_ids['ember']}").get_data(as_text=True)
    assert "Test Burn" not in detail
    assert intruder.get("/get_database_stats").get_json()["stats"]["collection_cards"] == 0
    options = intruder.get("/api/selection/options").get_json()
    assert options["binders"] == [] and options["decks"] == []


def test_clearing_and_deleting_all_touch_only_your_own_rows(intruder, sample_data, db):
    owned_before = db.execute(
        "SELECT COUNT(*) FROM user_collection WHERE owner_id = ?", (TEST_USER_ID,)
    ).fetchone()[0]
    assert intruder.post("/clear_collection").status_code == 200
    assert intruder.post("/delete_all_decks").status_code == 200
    assert (
        db.execute(
            "SELECT COUNT(*) FROM user_collection WHERE owner_id = ?", (TEST_USER_ID,)
        ).fetchone()[0]
        == owned_before
    )
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 1


def test_settings_are_per_user(intruder, client, db, seed):
    assert intruder.post("/set_theme/dark", headers={"Accept": "text/html"}).status_code == 302
    rows = db.execute("SELECT owner_id, key, value FROM settings").fetchall()
    assert [(r[1], r[2]) for r in rows] == [("theme", "dark")]
    assert rows[0][0] != TEST_USER_ID


def test_a_new_account_gets_its_own_my_collection(db, seed):
    from magic_collector import db as db_module
    from magic_collector.services import accounts

    with db_module.unit_of_work() as session:
        user = accounts.create_user(session, "newbie", "long enough pw")
        user_id = user.id
    rows = db.execute(
        "SELECT name FROM collection_groups WHERE owner_id = ?", (user_id,)
    ).fetchall()
    assert [tuple(r) for r in rows] == [("My Collection",)]


def test_the_same_card_can_be_owned_by_two_users(client, intruder, sample_data, db):
    ember = sample_data.card_ids["ember"]
    response = intruder.post("/add_to_collection", json={"card_id": ember, "quantity": 2})
    assert response.status_code == 200
    assert response.get_json()["non_foil_qty"] == 2
    rows = db.execute(
        "SELECT owner_id, quantity FROM user_collection WHERE card_id = ? AND is_foil = 0",
        (ember,),
    ).fetchall()
    assert sorted(r[1] for r in rows) == [2, 3]


def test_anonymous_visitors_see_the_catalog_with_nothing_owned(anon_client, sample_data):
    page = anon_client.get("/cards/tst").get_data(as_text=True)
    assert "Ember Bolt" in page
    results = anon_client.get("/search?owned=1").get_data(as_text=True)
    assert "Ember Bolt" not in results


def test_anonymous_currency_choice_is_a_cookie_only(anon_client, db):
    response = anon_client.post("/set_currency/EUR", headers={"Accept": "text/html"})
    assert response.status_code == 302
    assert "currency=EUR" in response.headers["Set-Cookie"]
    assert db.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0


def test_uploads_are_served_only_to_their_owner(client, intruder, upload_dir, sample_data, db):
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 10, 10)).save(buffer, "PNG")
    favorites = sample_data.binder_ids["favorites"]
    client.login_as(TEST_USER_ID)
    client.post(
        f"/collection_groups/{favorites}/update",
        data={"name": "Favorites", "image_file": (io.BytesIO(buffer.getvalue()), "t.png")},
        content_type="multipart/form-data",
    )
    url = db.execute(
        "SELECT image_url FROM collection_groups WHERE id = ?", (favorites,)
    ).fetchone()[0]
    assert url.startswith("/uploads/")
    assert client.get(url).status_code == 200
    other = client.application.test_client().login_as(
        db.execute("SELECT id FROM users WHERE username = 'intruder'").fetchone()[0]
    )
    assert other.get(url).status_code == 404


def test_a_missing_binder_page_goes_back_to_the_collection(client, sample_data):
    response = client.get("/collection/999999", headers={"Accept": "text/html"})
    assert response.status_code == 302
    assert response.headers["Location"] == "/collection"
    page = client.get("/collection").get_data(as_text=True)
    assert "That binder does not exist" in page


def test_deleting_a_missing_deck_or_binder_succeeds_without_changes(client, sample_data, db):
    before = _snapshot(db)
    assert client.post("/delete_deck", json={"deck_id": 999999}).get_json()["success"] is True
    deleted = client.post(
        "/collection_groups/999999/delete", headers={"Accept": "application/json"}
    )
    assert deleted.get_json()["success"] is True
    assert _snapshot(db) == before
