"""The one place that talks to api.scryfall.com.

Every Scryfall request in the project goes through :func:`request`. It sends
the required headers, spaces calls out with one process-wide limiter, and backs
off on HTTP 429. It does not import Flask, so the bulk loader can use it.

Rules come from https://scryfall.com/docs/api/rate-limits (terms T1-T4).
"""

import threading
import time
from importlib import metadata
from urllib.parse import urlsplit

import requests

BASE_URL = 'https://api.scryfall.com'
TIMEOUT_SECONDS = 30

# Minimum seconds between two calls in the same endpoint group.
SEARCH_INTERVAL = 0.5
MANIFEST_INTERVAL = 6.0
DEFAULT_INTERVAL = 0.1
_SLOW_PATHS = ('/cards/search', '/cards/named', '/cards/random', '/cards/collection')
_MANIFEST_PATH = '/cards/manifest'

RATE_LIMIT_WAIT_SECONDS = 30.0
MAX_RETRIES_ON_429 = 2


class ScryfallError(Exception):
    """Base class for every error raised by this module."""


class ScryfallNetworkError(ScryfallError):
    """The request never produced an HTTP response (timeout, DNS, connection)."""


class ScryfallRateLimited(ScryfallError):
    """Scryfall kept answering HTTP 429 after every allowed retry."""


def _app_version():
    try:
        return metadata.version('magic-collector')
    except metadata.PackageNotFoundError:
        return '0.0.0'


def default_headers():
    return {
        'User-Agent': f'MagicCollector/{_app_version()}',
        'Accept': 'application/json',
    }


def endpoint_group(path):
    """Return ``(group, interval)`` for a path such as ``/cards/search``."""
    path = '/' + path.lstrip('/')
    if path == _MANIFEST_PATH or path.startswith(_MANIFEST_PATH + '/'):
        return _MANIFEST_PATH, MANIFEST_INTERVAL
    for prefix in _SLOW_PATHS:
        if path == prefix or path.startswith(prefix + '/'):
            return prefix, SEARCH_INTERVAL
    return 'other', DEFAULT_INTERVAL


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
        return float(response.headers.get('Retry-After', 0))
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
    url = path if path.startswith('http') else BASE_URL + '/' + path.lstrip('/')
    group, interval = endpoint_group(urlsplit(url).path)

    headers = {**default_headers(), **(kwargs.pop('headers', None) or {})}
    kwargs.setdefault('timeout', TIMEOUT_SECONDS)

    for attempt in range(MAX_RETRIES_ON_429 + 1):
        limiter.wait(group, interval)
        try:
            response = requests.request(method, url, headers=headers, **kwargs)
        except requests.RequestException as exc:
            raise ScryfallNetworkError(f'Could not reach Scryfall: {exc}') from exc
        if getattr(response, 'status_code', None) != 429:
            return response
        if attempt < MAX_RETRIES_ON_429:
            sleep(max(RATE_LIMIT_WAIT_SECONDS, _retry_after_seconds(response)))
    raise ScryfallRateLimited(
        'Scryfall is rate limiting us (HTTP 429). Wait a few minutes and try again.'
    )


def download(url, **kwargs):
    """Stream a bulk file from ``*.scryfall.io``. Sends the headers; no rate limit."""
    headers = {**default_headers(), **(kwargs.pop('headers', None) or {})}
    kwargs.setdefault('timeout', TIMEOUT_SECONDS)
    try:
        return requests.get(url, headers=headers, stream=True, **kwargs)
    except requests.RequestException as exc:
        raise ScryfallNetworkError(f'Could not reach Scryfall: {exc}') from exc
