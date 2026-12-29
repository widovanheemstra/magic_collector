"""Accounts, login and the login guard (ticket 28)."""

import io
import re

import pytest
from conftest import _APP, _SETTINGS, DATABASE, TEST_PASSWORD, TEST_USERNAME

from magic_collector import Settings, create_app, db
from magic_collector.web.auth import ANONYMOUS_REDIRECTS, PUBLIC_ENDPOINTS


def _login(client, username=TEST_USERNAME, password=TEST_PASSWORD, next_url=""):
    return client.post(
        "/login",
        data={"username": username, "password": password, "next": next_url},
        headers={"Accept": "text/html"},
    )


def _signed_in(client):
    return client.get("/collection", headers={"Accept": "text/html"}).status_code == 200


def _url_for_rule(rule):
    values = {}
    for name, converter in rule._converters.items():
        values[name] = "1" if type(converter).__name__ == "IntegerConverter" else "x"
    if rule.endpoint == "static":
        values["filename"] = "css/app.css"
    path = rule.rule
    for name, value in values.items():
        path = re.sub(rf"<(?:[^:<>]+:)?{name}>", value, path)
    return path


def _rules():
    rules = [r for r in _APP.url_map.iter_rules()]
    return sorted(rules, key=lambda r: r.endpoint)


@pytest.mark.parametrize("rule", _rules(), ids=lambda r: r.endpoint)
def test_every_route_is_public_or_needs_a_login(rule, anon_client):
    method = sorted(rule.methods - {"HEAD", "OPTIONS"})[0]
    url = _url_for_rule(rule)
    response = anon_client.open(url, method=method, headers={"Accept": "text/html"})
    location = response.headers.get("Location", "")
    if rule.endpoint in PUBLIC_ENDPOINTS:
        assert "/login" not in location or rule.endpoint.startswith("accounts.")
        assert response.status_code != 401
    elif rule.endpoint in ANONYMOUS_REDIRECTS:
        assert response.status_code == 302 and location.endswith("/sets")
    elif url.startswith("/api/"):
        assert response.status_code == 401
    else:
        assert response.status_code == 302
        assert location.startswith("/login"), (rule.endpoint, location)


def test_the_public_list_names_only_real_endpoints():
    endpoints = {r.endpoint for r in _APP.url_map.iter_rules()}
    assert PUBLIC_ENDPOINTS - endpoints <= {"view_theme_demo"}  # debug-only route


def test_card_set_and_search_pages_are_public(anon_client, sample_data):
    for url in ("/sets", "/cards/tst", "/search", "/api/card_names"):
        assert anon_client.get(url).status_code == 200, url


def test_anonymous_json_request_gets_401(anon_client):
    response = anon_client.get("/api/selection/options")
    assert response.status_code == 401
    assert response.get_json()["success"] is False


def test_anonymous_page_redirects_to_login_with_next(anon_client):
    response = anon_client.get("/decks?x=1", headers={"Accept": "text/html"})
    assert response.status_code == 302
    assert response.headers["Location"] == "/login?next=/decks?x%3D1"


def test_login_signs_in_and_follows_next(anon_client, db):
    assert not _signed_in(anon_client)
    response = _login(anon_client, next_url="/decks")
    assert response.status_code == 302 and response.headers["Location"] == "/decks"
    assert _signed_in(anon_client)
    assert db.execute("SELECT last_login_at FROM users").fetchone()[0] is not None


def test_username_is_case_insensitive(anon_client):
    assert _login(anon_client, username=TEST_USERNAME.upper()).status_code == 302


@pytest.mark.parametrize("target", ["//evil.example/", "https://evil.example/", "/\\evil.example"])
def test_login_never_redirects_off_site(anon_client, target):
    response = _login(anon_client, next_url=target)
    assert response.headers["Location"] == "/"


def test_wrong_password_and_unknown_user_get_the_same_answer(anon_client):
    wrong = _login(anon_client, password="not the password")
    unknown = _login(anon_client, username="nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert "Wrong username or password." in wrong.get_data(as_text=True)
    assert "Wrong username or password." in unknown.get_data(as_text=True)
    assert not _signed_in(anon_client)


def test_login_posts_are_rate_limited(anon_client):
    codes = [_login(anon_client, password="guess").status_code for _ in range(11)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


def test_logout_needs_post_and_signs_out(client):
    assert client.get("/logout").status_code == 405
    response = client.post("/logout", headers={"Accept": "text/html"})
    assert response.status_code == 302 and response.headers["Location"] == "/login"
    assert not _signed_in(client)


def test_logout_without_csrf_token_is_refused(raw_client):
    assert raw_client.post("/logout").status_code == 400
    assert _signed_in(raw_client)


def test_sidebar_shows_the_user_and_logout(client, anon_client):
    page = client.get("/sets").get_data(as_text=True)
    assert TEST_USERNAME in page and 'action="/logout"' in page
    assert 'href="/login"' in anon_client.get("/sets").get_data(as_text=True)


def test_change_password(client, anon_client):
    wrong = client.post(
        "/account/password",
        data={
            "current": "nope",
            "password": "a new long password",
            "confirm": "a new long password",
        },
    )
    assert wrong.status_code == 400 and "current password is wrong" in wrong.get_data(as_text=True)
    mismatch = client.post(
        "/account/password",
        data={"current": TEST_PASSWORD, "password": "a new long password", "confirm": "other"},
    )
    assert mismatch.status_code == 400
    short = client.post(
        "/account/password",
        data={"current": TEST_PASSWORD, "password": "short", "confirm": "short"},
    )
    assert short.status_code == 400
    ok = client.post(
        "/account/password",
        data={
            "current": TEST_PASSWORD,
            "password": "a new long password",
            "confirm": "a new long password",
        },
    )
    assert ok.status_code == 302
    assert _login(anon_client).status_code == 401
    assert _login(anon_client, password="a new long password").status_code == 302


def test_signup_is_off_by_default(anon_client):
    assert anon_client.get("/signup").status_code == 404
    assert anon_client.post("/signup", data={"username": "new"}).status_code == 404


def _app_with(monkeypatch, **overrides):
    monkeypatch.setattr(db, "_engine", db._engine)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{DATABASE}",
        secret_key="test-secret",
        instance_dir=_SETTINGS.instance_dir,
        upload_dir=_SETTINGS.upload_dir,
        **overrides,
    )
    app = create_app(settings)
    app.config["TESTING"] = True
    app.test_client_class = _APP.test_client_class
    return app


def test_signup_when_allowed(monkeypatch, db):
    client = _app_with(monkeypatch, allow_signup=True).test_client()
    form = {"username": "newbie", "password": "long enough pw", "confirm": "long enough pw"}
    assert "Sign up" in client.get("/signup").get_data(as_text=True)
    response = client.post("/signup", data=form)
    assert response.status_code == 302
    assert _signed_in(client)
    row = db.execute("SELECT password_hash, is_admin FROM users WHERE username='newbie'").fetchone()
    assert row[0].startswith("$argon2id$") and row[1] == 0
    taken = (
        _app_with(monkeypatch, allow_signup=True)
        .test_client()
        .post("/signup", data={**form, "username": TEST_USERNAME})
    )
    assert taken.status_code == 400
    assert "cannot be used" in taken.get_data(as_text=True)


def test_single_user_mode_needs_no_login(monkeypatch, db):
    client = _app_with(monkeypatch, auth_mode="local-single-user").test_client()
    assert client.get("/collection").status_code == 200
    assert client.get("/login").status_code == 302
    page = client.get("/sets").get_data(as_text=True)
    assert "local" in page and 'action="/logout"' not in page
    row = db.execute("SELECT password_hash FROM users WHERE username='local'").fetchone()
    assert row is not None and row[0] is None


def test_single_user_mode_is_refused_on_a_public_host():
    with pytest.raises(ValueError, match="loopback"):
        Settings(_env_file=None, auth_mode="local-single-user", host="0.0.0.0")  # noqa: S104


def test_cli_create_user_and_set_password(monkeypatch, capsys, anon_client, db):
    from magic_collector import cli

    monkeypatch.setattr(cli, "Settings", lambda: _SETTINGS)
    monkeypatch.setattr("sys.stdin", io.StringIO("first password!\n"))
    assert cli.main(["create-user", "alice", "--admin", "--password-stdin"]) == 0
    assert "Created admin user 'alice'" in capsys.readouterr().out
    assert db.execute("SELECT is_admin FROM users WHERE username='alice'").fetchone()[0] == 1
    monkeypatch.setattr("sys.stdin", io.StringIO("x\n"))
    assert cli.main(["create-user", "alice", "--password-stdin"]) == 1  # taken / too short
    monkeypatch.setattr("sys.stdin", io.StringIO("second password!\n"))
    assert cli.main(["set-password", "alice", "--password-stdin"]) == 0
    assert _login(anon_client, "alice", "first password!").status_code == 401
    assert _login(anon_client, "alice", "second password!").status_code == 302
