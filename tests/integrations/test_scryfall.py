"""Unit tests for the shared Scryfall request helper (fake clock, mocked transport)."""

import subprocess
from pathlib import Path

import pytest
import requests

from magic_collector.integrations import scryfall as sc


class FakeClock:
    """Clock whose sleep() advances time instead of waiting."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class FakeResponse:
    def __init__(self, status_code=200, headers=None):
        self.status_code = status_code
        self.headers = headers or {}


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def limiter(clock):
    return sc.RateLimiter(clock=clock.time, sleep=clock.sleep)


@pytest.fixture
def transport(monkeypatch):
    calls = []
    responses = []

    def fake_request(method, url, **kwargs):
        calls.append({"method": method, "url": url, **kwargs})
        item = responses.pop(0) if responses else FakeResponse()
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(sc.requests, "request", fake_request)
    fake_request.calls = calls
    fake_request.responses = responses
    return fake_request


def _call(clock, limiter, path="/sets", method="GET", **kw):
    return sc.request(method, path, limiter=limiter, sleep=clock.sleep, **kw)


def test_every_request_sends_user_agent_accept_and_timeout(clock, limiter, transport):
    _call(clock, limiter, "/sets")
    sent = transport.calls[0]
    assert sent["url"] == "https://api.scryfall.com/sets"
    assert sent["headers"]["Accept"] == "application/json"
    assert sent["headers"]["User-Agent"].startswith("MagicCollector/")
    assert sent["headers"]["User-Agent"] != "MagicCollector/"
    assert sent["timeout"] == 30


def test_full_next_page_url_is_used_as_is(clock, limiter, transport):
    url = "https://api.scryfall.com/cards/search?q=set%3Alea&page=2"
    _call(clock, limiter, url)
    assert transport.calls[0]["url"] == url


@pytest.mark.parametrize(
    "path",
    [
        "/cards/search?q=set:lea",
        "/cards/named?exact=x",
        "/cards/random",
        "/cards/collection",
    ],
)
def test_slow_endpoints_wait_500ms(clock, limiter, transport, path):
    _call(clock, limiter, path)
    _call(clock, limiter, path)
    assert clock.sleeps == [pytest.approx(0.5)]


def test_manifest_waits_6_seconds(clock, limiter, transport):
    _call(clock, limiter, "/cards/manifest")
    _call(clock, limiter, "/cards/manifest")
    assert clock.sleeps == [pytest.approx(6.0)]


def test_other_endpoints_wait_100ms(clock, limiter, transport):
    for path in ("/sets", "/bulk-data", "/cards/abc-123"):
        clock.sleeps.clear()
        limiter.reset()
        _call(clock, limiter, path)
        _call(clock, limiter, path)
        assert clock.sleeps == [pytest.approx(0.1)], path


def test_groups_are_tracked_separately(clock, limiter, transport):
    _call(clock, limiter, "/cards/search?q=a")
    _call(clock, limiter, "/sets")
    assert clock.sleeps == []


def test_elapsed_time_counts_towards_the_interval(clock, limiter, transport):
    _call(clock, limiter, "/cards/search?q=a")
    clock.now += 0.3
    _call(clock, limiter, "/cards/search?q=a")
    assert clock.sleeps == [pytest.approx(0.2)]


def test_429_waits_30_seconds_then_retries(clock, limiter, transport):
    transport.responses[:] = [FakeResponse(429), FakeResponse(200)]
    response = _call(clock, limiter, "/sets")
    assert response.status_code == 200
    assert len(transport.calls) == 2
    assert 30 in clock.sleeps


def test_429_honours_longer_retry_after(clock, limiter, transport):
    transport.responses[:] = [FakeResponse(429, {"Retry-After": "75"}), FakeResponse(200)]
    _call(clock, limiter, "/sets")
    assert 75 in clock.sleeps


def test_repeated_429_raises_after_two_retries(clock, limiter, transport):
    transport.responses[:] = [FakeResponse(429)] * 5
    with pytest.raises(sc.ScryfallRateLimited):
        _call(clock, limiter, "/sets")
    assert len(transport.calls) == 3
    assert clock.sleeps.count(30) == 2


def test_network_error_becomes_scryfall_error(clock, limiter, transport):
    transport.responses[:] = [requests.Timeout("slow")]
    with pytest.raises(sc.ScryfallNetworkError) as exc:
        _call(clock, limiter, "/sets")
    assert isinstance(exc.value, sc.ScryfallError)


def test_http_errors_are_left_to_the_caller(clock, limiter, transport):
    transport.responses[:] = [FakeResponse(404)]
    assert _call(clock, limiter, "/cards/x").status_code == 404


def test_download_sends_headers(monkeypatch):
    seen = {}

    def fake_get(url, **kwargs):
        seen.update(kwargs, url=url)
        return FakeResponse()

    monkeypatch.setattr(sc.requests, "get", fake_get)
    sc.download("https://data.scryfall.io/bulk-data/x.json")
    assert seen["headers"]["Accept"] == "application/json"
    assert seen["headers"]["User-Agent"].startswith("MagicCollector/")
    assert seen["stream"] is True


def test_only_the_helper_mentions_the_scryfall_api_host():
    root = Path(__file__).resolve().parent.parent.parent
    tracked = subprocess.run(
        ["git", "ls-files", "*.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    offenders = [
        name
        for name in tracked
        if name
        not in ("src/magic_collector/integrations/scryfall.py", "scripts/smoke_scryfall_api.py")
        and not name.startswith("tests/")
        and "api.scryfall.com" in (root / name).read_text(encoding="utf-8")
    ]
    assert offenders == []


# --- Typed endpoints and payload validation (ticket 14) ---------------------


def test_get_card_returns_a_validated_card_and_none_on_404(scryfall):
    scryfall.card(lambda card_id: {"id": card_id, "name": "Ember Bolt", "layout": "normal"})
    card = sc.get_card("abc")
    assert card.name == "Ember Bolt"
    assert card.as_record()["layout"] == "normal"  # extra fields survive

    scryfall.card(lambda card_id: None)
    assert sc.get_card("gone") is None


def test_invalid_payload_raises_a_clear_error(scryfall):
    scryfall.card(lambda card_id: {"id": card_id})  # no name
    with pytest.raises(sc.ScryfallPayloadError, match="name"):
        sc.get_card("abc")


def test_get_sets_and_set_cards_validate_every_item(scryfall):
    scryfall.sets([{"id": "s1", "code": "tst", "name": "Test"}])
    assert [s.code for s in sc.get_sets()] == ["tst"]

    scryfall.sets([{"id": "s1", "name": "no code"}])
    with pytest.raises(sc.ScryfallPayloadError):
        sc.get_sets()

    scryfall.set_cards([{"id": "c1", "name": "A", "card_faces": [{"name": "A1"}, {"name": "A2"}]}])
    cards = sc.get_set_cards("tst")
    assert [f.name for f in cards[0].card_faces] == ["A1", "A2"]


def test_as_record_keeps_missing_fields_missing(scryfall):
    scryfall.card(lambda card_id: {"id": card_id, "name": "Plain"})
    record = sc.get_card("x").as_record()
    assert record == {"id": "x", "name": "Plain"}
