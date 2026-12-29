"""Ticket 24: central error answers, security headers, cookie flags, rate limits, vendored assets."""

import re
from pathlib import Path

import pytest

from magic_collector.services import catalog

TEMPLATES = Path(__file__).resolve().parents[2] / "src/magic_collector/templates"
# Ticket 26: the enforced policy, exactly.
EXPECTED_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
)
SECRET = "boom: SELECT * FROM cards at /Users/someone/app.py line 12"


@pytest.fixture
def broken_home(monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(catalog, "home_overview", explode)


def test_an_unexpected_error_shows_no_details_on_the_page(client, broken_home, caplog):
    resp = client.get("/", headers={"Accept": "text/html"})
    body = resp.get_data(as_text=True)
    assert resp.status_code == 500
    assert "Something went wrong" in body
    for leak in ("SELECT", "Traceback", "/Users/", "RuntimeError", "boom"):
        assert leak not in body
    assert SECRET in caplog.text  # but it is logged


def test_an_unexpected_error_answers_json_to_scripts(client, broken_home):
    resp = client.get("/", headers={"Accept": "*/*"})
    assert resp.status_code == 500
    assert resp.get_json() == {"success": False, "message": resp.get_json()["message"]}
    assert "boom" not in resp.get_data(as_text=True)


@pytest.mark.parametrize(
    ("method", "url", "status"),
    [
        ("get", "/no/such/page", 404),
        ("get", "/api/no_such_endpoint", 404),
        ("get", "/add_deck", 405),
        ("post", "/sets", 405),
    ],
)
def test_http_errors_use_the_central_handler(client, method, url, status):
    resp = getattr(client, method)(url, headers={"Accept": "application/json"})
    assert resp.status_code == status
    assert resp.get_json()["success"] is False


def test_a_404_page_is_html_for_browsers(client):
    resp = client.get("/no/such/page", headers={"Accept": "text/html"})
    assert resp.status_code == 404 and "Not found" in resp.get_data(as_text=True)


def test_a_405_keeps_the_allow_header(client):
    assert "POST" in client.get("/add_deck").headers["Allow"]


def test_security_headers_on_every_response(client, sample_data):
    for url in ("/", "/sets", "/api/card_names?q=em", "/no/such/page"):
        headers = client.get(url).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "camera=()" in headers["Permissions-Policy"]
        assert headers["Content-Security-Policy"] == EXPECTED_CSP
        assert "Content-Security-Policy-Report-Only" not in headers


def test_session_cookie_is_httponly_and_lax(client):
    client.post("/set_currency/EUR")
    cookies = client.get_cookie("session"), client.get_cookie("currency")
    for cookie in cookies:
        assert cookie is not None and cookie.http_only and cookie.same_site == "Lax"


def test_cookies_are_secure_when_not_local(tmp_path, monkeypatch):
    from magic_collector import Settings, create_app, db

    # create_app configures the engine global; monkeypatch restores it afterwards.
    monkeypatch.setattr(db, "_engine", db._engine)
    app = create_app(
        Settings(
            _env_file=None,
            host="0.0.0.0",
            secret_key="k",
            database_url=f"sqlite:///{tmp_path}/x.db",
            instance_dir=str(tmp_path),
        )
    )
    assert app.config["SESSION_COOKIE_SECURE"] is True


@pytest.fixture
def tight_limits(monkeypatch):
    from conftest import _APP

    settings = _APP.config["SETTINGS"]
    monkeypatch.setitem(
        _APP.config,
        "SETTINGS",
        settings.model_copy(
            update={"rate_limit_api": "2 per minute", "rate_limit_scryfall": "1 per minute"}
        ),
    )


def test_public_json_api_is_rate_limited(client, tight_limits):
    codes = [client.get("/api/card_names?q=em").status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    resp = client.get("/api/card_names?q=em")
    assert resp.get_json()["success"] is False and "Retry-After" in resp.headers


def test_scryfall_routes_are_rate_limited(client, tight_limits, scryfall):
    scryfall.sets([])
    first = client.post("/fetch_sets")
    second = client.post("/fetch_sets", headers={"Accept": "text/html"})
    assert first.status_code == 200
    assert second.status_code == 429 and "Too many requests" in second.get_data(as_text=True)


def test_no_cdn_scripts_or_unpinned_assets_in_templates():
    for path in TEMPLATES.glob("*.html"):
        html = path.read_text()
        for tag in re.findall(r"<(?:script|link)\b[^>]*>", html):
            url = re.search(r'(?:src|href)="(https?://[^"]+)"', tag)
            if url and (tag.startswith("<script") or 'rel="stylesheet"' in tag):
                assert "integrity=" in tag and "crossorigin" in tag, f"{path.name}: {tag}"
        assert "lucide@0" not in html


def test_vendored_assets_are_served(client):
    for path in (
        "/static/vendor/bootstrap-5.1.3/bootstrap.min.css",
        "/static/vendor/bootstrap-5.1.3/bootstrap.bundle.min.js",
        "/static/vendor/lucide-0.577.0/lucide.min.js",
        "/static/vendor/fonts/barlow.css",
    ):
        assert client.get(path).status_code == 200


def test_serve_runs_waitress(monkeypatch, capsys):
    import waitress
    from conftest import _SETTINGS

    from magic_collector import cli

    calls = {}
    monkeypatch.setattr(cli, "Settings", lambda: _SETTINGS)
    monkeypatch.setattr(waitress, "serve", lambda app, **kw: calls.update(kw))
    assert cli.main(["serve", "--threads", "2"]) == 0
    assert calls == {"host": "127.0.0.1", "port": 5001, "threads": 2}


def test_templates_carry_no_inline_styles():
    # style-src 'self' forbids style="" and <style>; the debug theme demo has its own policy.
    for path in TEMPLATES.glob("*.html"):
        if path.name == "theme_demo.html":
            continue
        html = path.read_text()
        assert not re.search(r"\sstyle\s*=", html), path.name
        assert "<style" not in html, path.name


def test_static_scripts_set_no_style_attributes():
    js_root = TEMPLATES.parent / "static/js"
    for path in js_root.rglob("*.js"):
        source = path.read_text()
        assert "setAttribute('style'" not in source and 'style="' not in source, path.name
