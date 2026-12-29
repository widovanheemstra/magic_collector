"""Ticket 22: every state-changing request needs a CSRF token; no state changes over GET."""

import os
import stat

import pytest

from magic_collector import Settings
from magic_collector.web.security import MissingSecretKey, resolve_secret_key


@pytest.mark.parametrize(
    ("url", "kwargs"),
    [
        ("/add_deck", {"json": {"name": "Deck"}}),
        ("/set_currency/EUR", {}),
        ("/set_theme/dark", {}),
        ("/clear_collection", {}),
        ("/collection_groups", {"data": {"name": "Binder"}}),
    ],
)
def test_post_without_a_token_is_refused(raw_client, db, url, kwargs):
    resp = raw_client.post(url, **kwargs)
    assert resp.status_code == 400
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0] == 1


def test_a_json_post_without_a_token_answers_json(raw_client):
    resp = raw_client.post("/add_deck", json={"name": "Deck"})
    data = resp.get_json()
    assert resp.status_code == 400 and data["success"] is False and "Reload" in data["message"]


def test_a_form_post_without_a_token_shows_an_error_page(raw_client):
    resp = raw_client.post(
        "/collection_groups", data={"name": "B"}, headers={"Accept": "text/html"}
    )
    assert resp.status_code == 400
    assert "text/html" in resp.content_type and "Reload the page" in resp.get_data(as_text=True)


def test_a_wrong_token_is_refused(raw_client):
    resp = raw_client.post("/add_deck", json={"name": "Deck"}, headers={"X-CSRFToken": "forged"})
    assert resp.status_code == 400


def test_post_with_a_header_token_works(client, db):
    assert client.post("/add_deck", json={"name": "Deck"}).status_code == 200
    assert db.execute("SELECT name FROM decks").fetchone()[0] == "Deck"


def test_post_with_a_form_field_token_works(raw_client, db):
    token = raw_client.csrf_token()
    resp = raw_client.post("/collection_groups", data={"name": "Binder", "csrf_token": token})
    assert resp.status_code == 302
    assert db.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0] == 2


@pytest.mark.parametrize(
    "url",
    ["/set_currency/EUR", "/set_theme/dark", "/refresh_card/some-id", "/collection/1/make_deck"],
)
def test_state_changing_routes_refuse_get(client, url):
    assert client.get(url).status_code == 405


def test_pages_carry_the_token_and_the_fetch_helper(client, sample_data):
    html = client.get(f"/collection/{sample_data.binder_ids['favorites']}").get_data(as_text=True)
    assert '<meta name="csrf-token" content="' in html
    assert "/static/js/csrf.js" in html
    assert 'name="csrf_token"' in html


def test_every_post_form_carries_a_token():
    from pathlib import Path

    templates = Path(__file__).resolve().parents[2] / "src/magic_collector/templates"
    for path in templates.glob("*.html"):
        html = path.read_text()
        for chunk in html.split("<form")[1:]:
            tag, _, body = chunk.partition(">")
            if 'method="POST"' in tag:
                assert 'name="csrf_token"' in body.split("</form>")[0], f"{path.name}: {tag}"


def test_referrer_from_another_site_is_not_followed(client):
    resp = client.post("/set_currency/EUR", headers={"Referer": "https://evil.example/x"})
    assert resp.status_code == 302 and resp.headers["Location"] == "/"


def test_local_secret_key_is_generated_once_with_mode_600(tmp_path):
    settings = Settings(_env_file=None, instance_dir=str(tmp_path / "inst"))
    first = resolve_secret_key(settings)
    assert first and first == resolve_secret_key(settings)
    mode = stat.S_IMODE(os.stat(tmp_path / "inst" / "secret_key").st_mode)
    assert mode == 0o600


def test_a_public_host_needs_a_secret_key(tmp_path):
    settings = Settings(_env_file=None, host="0.0.0.0", instance_dir=str(tmp_path))
    with pytest.raises(MissingSecretKey):
        resolve_secret_key(settings)
    assert resolve_secret_key(settings.model_copy(update={"secret_key": "k"})) == "k"
