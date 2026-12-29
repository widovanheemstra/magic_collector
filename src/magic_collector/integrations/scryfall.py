"""The one place that talks to api.scryfall.com.

Every Scryfall request in the project goes through :func:`request`. It sends
the required headers, spaces calls out with one process-wide limiter, and backs
off on HTTP 429. It does not import Flask, so the bulk loader can use it.

Rules come from https://scryfall.com/docs/api/rate-limits (terms T1-T4).
"""

import gzip
import json
import threading
import time
from collections.abc import Sequence
from importlib import metadata
from typing import Any
from urllib.parse import quote, urlsplit

import pydantic
import requests

from magic_collector.schemas.scryfall import (
    BulkDataInfo,
    BulkDataList,
    ScryfallCard,
    ScryfallCollectionResult,
    ScryfallList,
    ScryfallSet,
)

BASE_URL = "https://api.scryfall.com"
TIMEOUT_SECONDS = 30

# Minimum seconds between two calls in the same endpoint group.
SEARCH_INTERVAL = 0.5
MANIFEST_INTERVAL = 6.0
DEFAULT_INTERVAL = 0.1
_SLOW_PATHS = ("/cards/search", "/cards/named", "/cards/random", "/cards/collection")
_MANIFEST_PATH = "/cards/manifest"

RATE_LIMIT_WAIT_SECONDS = 30.0
MAX_RETRIES_ON_429 = 2


class ScryfallError(Exception):
    """Base class for every error raised by this module."""


class ScryfallNetworkError(ScryfallError):
    """The request never produced an HTTP response (timeout, DNS, connection)."""


class ScryfallRateLimited(ScryfallError):
    """Scryfall kept answering HTTP 429 after every allowed retry."""


class ScryfallHTTPError(ScryfallError):
    """Scryfall answered with an HTTP error status."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class ScryfallPayloadError(ScryfallError):
    """Scryfall answered, but the body is not what the app expects."""


def _app_version():
    try:
        return metadata.version("magic-collector")
    except metadata.PackageNotFoundError:
        return "0.0.0"


def default_headers():
    return {
        "User-Agent": f"MagicCollector/{_app_version()}",
        "Accept": "application/json",
    }


def endpoint_group(path):
    """Return ``(group, interval)`` for a path such as ``/cards/search``."""
    path = "/" + path.lstrip("/")
    if path == _MANIFEST_PATH or path.startswith(_MANIFEST_PATH + "/"):
        return _MANIFEST_PATH, MANIFEST_INTERVAL
    for prefix in _SLOW_PATHS:
        if path == prefix or path.startswith(prefix + "/"):
            return prefix, SEARCH_INTERVAL
    return "other", DEFAULT_INTERVAL


class RateLimiter:
    """Thread-safe minimum spacing per endpoint group."""

    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next_allowed = {}

    def wait(self, group, interval):
        # Reserve the slot under the lock, sleep outside it, so concurrent
        # callers queue up one interval apart without blocking other groups.
        with self._lock:
            now = self._clock()
            start = max(now, self._next_allowed.get(group, now))
            self._next_allowed[group] = start + interval
        delay = start - now
        if delay > 0:
            self._sleep(delay)

    def reset(self):
        with self._lock:
            self._next_allowed.clear()


_limiter = RateLimiter()
_sleep = time.sleep


def _retry_after_seconds(response):
    try:
        return float(response.headers.get("Retry-After", 0))
    except (TypeError, ValueError, AttributeError):
        return 0.0


def request(method, path, *, limiter=None, sleep=None, **kwargs):
    """Send one request to Scryfall and return the ``requests`` response.

    ``path`` is a path under api.scryfall.com (``/sets``) or a full
    ``https://api.scryfall.com/...`` URL such as a ``next_page`` link. Callers
    still call ``raise_for_status()``; this function only deals with headers,
    pacing, HTTP 429, and transport failures.
    """
    limiter = limiter or _limiter
    sleep = sleep or _sleep
    url = path if path.startswith("http") else BASE_URL + "/" + path.lstrip("/")
    group, interval = endpoint_group(urlsplit(url).path)

    headers = {**default_headers(), **(kwargs.pop("headers", None) or {})}
    timeout = kwargs.pop("timeout", TIMEOUT_SECONDS)

    for attempt in range(MAX_RETRIES_ON_429 + 1):
        limiter.wait(group, interval)
        try:
            response = requests.request(method, url, headers=headers, timeout=timeout, **kwargs)
        except requests.RequestException as exc:
            raise ScryfallNetworkError(f"Could not reach Scryfall: {exc}") from exc
        if getattr(response, "status_code", None) != 429:
            return response
        if attempt < MAX_RETRIES_ON_429:
            sleep(max(RATE_LIMIT_WAIT_SECONDS, _retry_after_seconds(response)))
    raise ScryfallRateLimited(
        "Scryfall is rate limiting us (HTTP 429). Wait a few minutes and try again."
    )


def download(url, **kwargs):
    """Stream a bulk file from ``*.scryfall.io``. Sends the headers; no rate limit."""
    headers = {**default_headers(), **(kwargs.pop("headers", None) or {})}
    timeout = kwargs.pop("timeout", TIMEOUT_SECONDS)
    try:
        return requests.get(url, headers=headers, stream=True, timeout=timeout, **kwargs)
    except requests.RequestException as exc:
        raise ScryfallNetworkError(f"Could not reach Scryfall: {exc}") from exc


# ---------------------------------------------------------------------------
# Typed endpoints. Each one validates the payload and raises a ScryfallError
# subclass on failure, so callers handle one exception family.
# ---------------------------------------------------------------------------


def _json(response: Any, what: str) -> Any:
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        status = getattr(exc.response, "status_code", None)
        raise ScryfallHTTPError(f"Scryfall refused {what} (HTTP {status}).", status) from exc
    try:
        return response.json()
    except ValueError as exc:
        raise ScryfallPayloadError(f"Scryfall sent a body for {what} that is not JSON.") from exc


def _validate[M: pydantic.BaseModel](model: type[M], payload: Any, what: str) -> M:
    try:
        return model.model_validate(payload)
    except pydantic.ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()[:3]
        )
        raise ScryfallPayloadError(f"Unexpected Scryfall payload for {what}: {problems}") from exc


def get_sets() -> list[ScryfallSet]:
    """Every set Scryfall knows (``GET /sets``)."""
    body = _validate(ScryfallList, _json(request("GET", "/sets"), "the set list"), "the set list")
    return [_validate(ScryfallSet, item, "a set") for item in body.data]


def get_set_cards(set_code: str) -> list[ScryfallCard]:
    """Every card of one set, following Scryfall's pages (``GET /cards/search``)."""
    cards: list[ScryfallCard] = []
    url: str | None = f"/cards/search?q=set:{quote(set_code, safe='')}"
    while url:
        page = _validate(
            ScryfallList, _json(request("GET", url), f"set {set_code}"), f"set {set_code}"
        )
        cards.extend(
            _validate(ScryfallCard, item, f"a card of set {set_code}") for item in page.data
        )
        url = page.next_page if page.has_more else None
    return cards


def get_card(card_id: str) -> ScryfallCard | None:
    """One card by Scryfall id, or None when Scryfall no longer has it (HTTP 404)."""
    response = request("GET", f"/cards/{quote(card_id, safe='')}")
    if getattr(response, "status_code", None) == 404:
        return None
    try:
        return _validate(ScryfallCard, _json(response, f"card {card_id}"), f"card {card_id}")
    except ScryfallHTTPError as exc:
        if exc.status_code == 404:
            return None
        raise


def get_cards_collection(identifiers: Sequence[dict[str, Any]]) -> ScryfallCollectionResult:
    """Look up up to 75 cards at once (``POST /cards/collection``)."""
    response = request("POST", "/cards/collection", json={"identifiers": list(identifiers)})
    return _validate(ScryfallCollectionResult, _json(response, "a card lookup"), "a card lookup")


def get_bulk_data_info() -> list[BulkDataInfo]:
    """The bulk files Scryfall offers (``GET /bulk-data``)."""
    body = _validate(
        BulkDataList, _json(request("GET", "/bulk-data"), "the bulk data list"), "bulk data list"
    )
    return body.data


def download_bulk_file(info: BulkDataInfo) -> list[dict[str, Any]]:
    """Download one bulk file (a JSON array, gzip-compressed or plain) as raw card dicts."""
    response = download(info.download_uri)
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise ScryfallHTTPError(
            f"Scryfall refused the {info.type} download.",
            getattr(exc.response, "status_code", None),
        ) from exc
    try:
        if response.headers.get("content-encoding") == "gzip" or info.download_uri.endswith(".gz"):
            with gzip.open(response.raw, "rt", encoding="utf-8") as handle:
                data = json.load(handle)
        else:
            data = response.json()
    except (ValueError, OSError, EOFError) as exc:
        raise ScryfallPayloadError(f"The {info.type} bulk file is not valid JSON.") from exc
    if not isinstance(data, list):
        raise ScryfallPayloadError(f"The {info.type} bulk file is not a JSON array.")
    return data
