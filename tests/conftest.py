"""Test harness: drive the app end to end through the Flask test client.

The pattern (see AGENTS.md > Testing):

* The app comes from ``create_app(Settings(...))`` pointing at a throwaway
  SQLite file. Nothing reads the environment at import time.
* The schema comes from the Alembic migrations (``upgrade head``), once per
  session. Every test then starts from an empty database: the autouse
  ``fresh_db`` fixture wipes every table found in ``sqlite_master`` (except
  ``alembic_version``) and recreates My Collection, as the baseline migration
  does.
* Seed data comes from the ``seed`` fixture; ``sample_data`` is the canonical
  world most route tests share.
* Tests assert external behavior only: status codes, redirect targets,
  rendered HTML, JSON payloads, and database state.
"""

import atexit
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from types import SimpleNamespace

import pytest
from flask import session as flask_session
from flask.testing import FlaskClient
from flask_wtf.csrf import generate_csrf

from magic_collector import Settings, create_app, migrate

_TMP_DIR = tempfile.mkdtemp(prefix="magic_collector_tests_")
atexit.register(shutil.rmtree, _TMP_DIR, ignore_errors=True)

DATABASE = os.path.join(_TMP_DIR, "test.db")
_REAL_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "magic_collector.db"
)

# _env_file=None: a developer's local .env must not leak into the tests.
_SETTINGS = Settings(
    _env_file=None,
    database_url=f"sqlite:///{DATABASE}",
    secret_key="test-secret",
    instance_dir=os.path.join(_TMP_DIR, "instance"),
    upload_dir=os.path.join(_TMP_DIR, "uploads"),
)
migrate.upgrade_database(_SETTINGS.database_url)
_APP = create_app(_SETTINGS)
_APP.config["TESTING"] = True

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}

# The user every ``client`` is signed in as (ticket 28). Hashed once per session.
TEST_USER_ID = 1
TEST_USERNAME = "tester"
TEST_PASSWORD = "correct horse battery"  # noqa: S105 (test fixture)
_TEST_PASSWORD_HASH = None


def _test_password_hash():
    global _TEST_PASSWORD_HASH
    if _TEST_PASSWORD_HASH is None:
        from magic_collector.services.accounts import hash_password

        _TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)
    return _TEST_PASSWORD_HASH


class CsrfClient(FlaskClient):
    """Test client that sends a valid CSRF token with every state-changing request.

    Set ``send_csrf = False`` (the ``raw_client`` fixture) to test the protection itself.
    """

    send_csrf = True

    def login_as(self, user_id=TEST_USER_ID):
        """Sign this client in as ``user_id`` (as Flask-Login does after a login)."""
        with self.session_transaction() as sess:
            sess["_user_id"] = str(user_id)
            sess["_fresh"] = True
        return self

    def logout(self):
        """Drop the signed-in user from this client's session."""
        with self.session_transaction() as sess:
            sess.pop("_user_id", None)
        return self

    def csrf_token(self):
        """A signed token for this client's session (created on first use)."""
        with self.session_transaction() as sess:
            raw = sess.get("csrf_token")
        with self.application.test_request_context():
            if raw:
                flask_session["csrf_token"] = raw
            token = generate_csrf()
            raw = flask_session["csrf_token"]
        with self.session_transaction() as sess:
            sess["csrf_token"] = raw
        return token

    def open(self, *args, **kwargs):
        method = str(kwargs.get("method", "GET")).upper()
        if self.send_csrf and method not in _SAFE_METHODS and not args[1:]:
            headers = dict(kwargs.get("headers") or {})
            if "X-CSRFToken" not in headers:
                headers["X-CSRFToken"] = self.csrf_token()
            kwargs["headers"] = headers
        return super().open(*args, **kwargs)


_APP.test_client_class = CsrfClient

assert _APP.config["SETTINGS"].database_path == DATABASE, "create_app did not use the test database"
assert os.path.abspath(DATABASE) != os.path.abspath(_REAL_DB), (
    "tests must never point at the real database"
)

_TABLES_WIPED = (
    "SELECT name FROM sqlite_master WHERE type='table' "
    "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
)


def connect():
    """Open the test database with rows accessible by column name."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def _insert(table, row):
    """Insert one row built from a {column: value} dict."""
    with closing(connect()) as conn:
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(row.values()))
        conn.commit()


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Each test starts with fresh rate-limit counters."""
    from magic_collector.web.limits import limiter

    limiter.reset()


@pytest.fixture(autouse=True)
def fresh_db():
    """Empty database + full schema (My Collection recreated)."""
    with closing(connect()) as conn:
        tables = [r[0] for r in conn.execute(_TABLES_WIPED)]
        for table in tables:
            conn.execute(f"DELETE FROM {table}")
        conn.execute(
            "INSERT INTO users (id, username, password_hash, is_admin) VALUES (?, ?, ?, 1)",
            (TEST_USER_ID, TEST_USERNAME, _test_password_hash()),
        )
        conn.execute(
            "INSERT INTO collection_groups (name, owner_id) VALUES ('My Collection', ?)",
            (TEST_USER_ID,),
        )
        conn.commit()
    yield


@pytest.fixture
def client(monkeypatch):
    """Flask test client driving the app end to end, signed in, sending CSRF tokens."""
    return _APP.test_client().login_as()


@pytest.fixture
def anon_client():
    """Test client with nobody signed in."""
    return _APP.test_client()


@pytest.fixture
def upload_dir():
    """The test upload folder, emptied before the test."""
    root = _SETTINGS.upload_path
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root, exist_ok=True)
    return root


@pytest.fixture
def raw_client():
    """Test client that sends no CSRF token, for testing the protection."""
    client = _APP.test_client().login_as()
    client.send_csrf = False
    return client


@pytest.fixture
def session():
    """SQLAlchemy session on the test database, for service-level tests."""
    from magic_collector import db as db_module

    with _APP.app_context():
        yield db_module.get_session()


@pytest.fixture
def db():
    """Connection to the test database, for asserting resulting database state."""
    conn = connect()
    yield conn
    conn.close()


_LOCAL_SCRIPT = re.compile(r'<script\b[^>]*\bsrc="(/static/[^"]+\.js)(?:\?v=\d+)?"')


def with_scripts(client, url):
    """A page's HTML followed by the source of every local script it loads.

    Page behaviour lives in static/js/ (ticket 25); tests that check what a
    page's script does read it through here.
    """
    html = client.get(url).get_data(as_text=True)
    sources = [client.get(src).get_data(as_text=True) for src in _LOCAL_SCRIPT.findall(html)]
    return "\n".join([html, *sources])


def page_json(html, block_id):
    """The decoded ``|tojson`` block ``<script type="application/json" id=block_id>``."""
    match = re.search(
        rf'<script type="application/json" id="{re.escape(block_id)}">(.*?)</script>', html, re.S
    )
    assert match, f"{block_id} block not found"
    return json.loads(match.group(1))


def builder_view(client, deck_id):
    """The deck builder's view of a saved deck: the page's ``deck-builder-data`` block."""
    response = client.get(f"/deck/{deck_id}")
    assert response.status_code == 200
    return page_json(response.get_data(as_text=True), "deck-builder-data")


def script_tag(name):
    """The start of the deferred <script> tag rendered for static/js/<name> (``?v=`` follows)."""
    return f'<script defer src="/static/js/{name}?v='


_STAT_BOX = re.compile(
    r'<(?:a|div) class="mc-home-stat"[^>]*>\s*'
    r'<span class="mc-stat-num">([^<]*)</span>\s*'
    r'<span class="mc-stat-label">([^<]*)</span>'
)


def stat_boxes(html):
    """The stat boxes of a page as ``{label: number}`` (both as rendered text)."""
    return {label: num for num, label in _STAT_BOX.findall(html)}


class Seed:
    """Insert fixture rows using the schema and JSON shapes the app expects."""

    def set(self, code="tst", name="Test Set", **overrides):
        row = {
            "id": code.upper(),
            "code": code,
            "name": name,
            "set_type": "core",
            "released_at": "2021-05-01",
            "card_count": 0,
            "digital": 0,
            "foil_only": 0,
            "nonfoil_only": 0,
        }
        row.update(overrides)
        _insert("sets", row)
        return row["code"]

    def card(self, name, set_code="tst", collector_number="1", keywords=None, **overrides):
        """Insert one card; JSON columns accept Python objects or raw strings.

        `keywords` inserts keyword-ability rows into card_keywords (used by the
        structured abilities search). When omitted, no rows exist and search
        falls back to oracle text for legacy cards.
        """
        with closing(connect()) as conn:
            set_row = conn.execute("SELECT name FROM sets WHERE code = ?", (set_code,)).fetchone()
        set_name = set_row["name"] if set_row else set_code

        json_defaults = {
            "colors": [],
            "color_identity": [],
            "legalities": {},
            "games": ["paper"],
            "finishes": ["nonfoil", "foil"],
            "prices": {"usd": "1.00", "eur": "0.90", "usd_foil": "2.00", "eur_foil": "1.80"},
            "related_uris": {},
            "purchase_uris": {},
            "image_uris": {},
            "card_faces": [],
        }
        row = {
            "id": f"{set_code}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}",
            "name": name,
            "mana_cost": "",
            "cmc": 0,
            "type_line": "Card",
            "oracle_text": "",
            "power": None,
            "toughness": None,
            "set_id": set_code,
            "set_code": set_code,
            "set_name": set_name,
            "collector_number": collector_number,
            "rarity": "common",
            "artist": "Test Artist",
            "border_color": "black",
            "frame": "2015",
            "reserved": 0,
            "foil": 1,
            "nonfoil": 1,
            "oversized": 0,
            "promo": 0,
            "reprint": 0,
            "variation": 0,
            "full_art": 0,
            "textless": 0,
            "booster": 1,
            "story_spotlight": 0,
            "edhrec_rank": None,
            "penny_rank": None,
        }
        row.update({k: json.dumps(v) for k, v in json_defaults.items()})
        for key, value in overrides.items():
            if key in json_defaults and not isinstance(value, str):
                value = json.dumps(value)
            row[key] = value

        _insert("cards", row)
        if keywords:
            with closing(connect()) as conn:
                for keyword in keywords:
                    conn.execute(
                        "INSERT OR IGNORE INTO card_keywords (card_id, keyword) VALUES (?, ?)",
                        (row["id"], keyword),
                    )
                conn.commit()
        return row["id"]

    def user(self, username="other", password_hash=None, is_admin=False):
        """Create another user with their own My Collection; returns the user id."""
        with closing(connect()) as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
                (username, password_hash, int(is_admin)),
            )
            user_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO collection_groups (name, owner_id) VALUES ('My Collection', ?)",
                (user_id,),
            )
            conn.commit()
            return user_id

    def binder(self, name, owner=TEST_USER_ID):
        """Create a custom binder (hand-picked selection); returns its id."""
        with closing(connect()) as conn:
            conn.execute(
                "INSERT INTO collection_groups (name, owner_id) VALUES (?, ?)", (name, owner)
            )
            conn.commit()
            return conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    def my_collection(self, owner=TEST_USER_ID):
        """Id of the owner's My Collection (the pool's group)."""
        with closing(connect()) as conn:
            return conn.execute(
                "SELECT id FROM collection_groups WHERE set_code IS NULL "
                "AND name = 'My Collection' AND owner_id = ?",
                (owner,),
            ).fetchone()[0]

    def quantity(self, card_id, quantity, is_foil=False, group_id=None, owner=TEST_USER_ID):
        """Add `quantity` copies of a card to the pool (foil/non-foil split).

        My Collection is the default target. When `group_id` names a custom
        binder, the row also becomes a member of that binder — ownership itself
        is still recorded once in the pool.
        """
        with closing(connect()) as conn:
            if group_id is None:
                group_id = conn.execute(
                    "SELECT id FROM collection_groups WHERE set_code IS NULL "
                    "AND name = 'My Collection' AND owner_id = ?",
                    (owner,),
                ).fetchone()["id"]
            conn.execute(
                "INSERT INTO user_collection (card_id, quantity, is_foil, owner_id) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(owner_id, card_id, is_foil) "
                "DO UPDATE SET quantity = quantity + excluded.quantity",
                (card_id, quantity, int(is_foil), owner),
            )
            group_row = conn.execute(
                "SELECT set_code, name FROM collection_groups WHERE id = ?", (group_id,)
            ).fetchone()
            if group_row and group_row["set_code"] is None and group_row["name"] != "My Collection":
                conn.execute(
                    "INSERT OR IGNORE INTO binder_cards (group_id, card_id) VALUES (?, ?)",
                    (group_id, card_id),
                )
            conn.commit()

    def deck(
        self,
        name,
        main=(),
        sideboard=(),
        format="standard",
        description="",
        owner=TEST_USER_ID,
        commanders=(),
    ):
        """Create a deck with main/sideboard card rows; returns the deck id.

        Card entries are (name, quantity) tuples or plain names (quantity 1); the
        main-deck rows of the names in `commanders` are marked as commanders.
        """
        with closing(connect()) as conn:
            conn.execute(
                "INSERT INTO decks (name, description, format, owner_id) VALUES (?, ?, ?, ?)",
                (name, description, format, owner),
            )
            deck_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            for entries, is_sideboard in ((main, 0), (sideboard, 1)):
                for entry in entries:
                    card_name, qty = entry if isinstance(entry, tuple) else (entry, 1)
                    conn.execute(
                        "INSERT INTO deck_cards "
                        "(deck_id, card_name, quantity, is_sideboard, is_commander) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            deck_id,
                            card_name,
                            qty,
                            is_sideboard,
                            not is_sideboard and card_name in commanders,
                        ),
                    )
            conn.commit()
            return deck_id


@pytest.fixture
def seed(fresh_db):
    """Seeding helpers: seed.set/card/binder/my_collection/quantity/deck(...)."""
    return Seed()


@pytest.fixture
def sample_data(seed):
    """The canonical fixture world shared by the route tests.

    Two sets, three cards, My Collection plus a custom "Favorites" binder,
    foil/non-foil quantities, and one deck whose card names all resolve in
    the cards table.
    """
    tst = seed.set("tst", "Test Set")
    xyz = seed.set("xyz", "Other Set", set_type="expansion", released_at="2022-07-15")

    ember = seed.card(
        "Ember Bolt",
        set_code=tst,
        collector_number="1",
        mana_cost="{R}",
        cmc=1,
        type_line="Instant",
        oracle_text="Ember Bolt deals 3 damage to any target.",
        colors=["R"],
        color_identity=["R"],
        rarity="common",
        prices={"usd": "0.25", "eur": "0.20", "usd_foil": "1.00", "eur_foil": "0.90"},
    )
    tide = seed.card(
        "Tide Caller",
        set_code=xyz,
        collector_number="17",
        mana_cost="{1}{U}",
        cmc=2,
        type_line="Creature — Merfolk Wizard",
        power="2",
        toughness="1",
        oracle_text="Islandwalk",
        colors=["U"],
        color_identity=["U"],
        rarity="uncommon",
        prices={"usd": "1.50", "eur": "1.20", "usd_foil": "3.00", "eur_foil": "2.40"},
    )
    steel = seed.card(
        "Steel Guardian",
        set_code=tst,
        collector_number="42",
        mana_cost="{3}",
        cmc=3,
        type_line="Artifact Creature — Golem",
        power="2",
        toughness="4",
        oracle_text="Vigilance",
        colors=[],
        color_identity=[],
        rarity="rare",
        prices={"usd": "3.00", "eur": "2.60", "usd_foil": "5.00", "eur_foil": "4.40"},
    )

    my_collection = seed.my_collection()
    favorites = seed.binder("Favorites")

    seed.quantity(ember, 3)  # My Collection, non-foil
    seed.quantity(ember, 1, is_foil=True)  # My Collection, foil
    seed.quantity(steel, 1)  # My Collection, non-foil
    seed.quantity(tide, 2, group_id=favorites)  # Favorites, non-foil

    deck_id = seed.deck(
        "Test Burn",
        main=[("Ember Bolt", 4), ("Tide Caller", 2)],
        sideboard=[("Steel Guardian", 1)],
        format="standard",
    )

    return SimpleNamespace(
        set_codes={"tst": tst, "xyz": xyz},
        card_ids={"ember": ember, "tide": tide, "steel": steel},
        binder_ids={"favorites": favorites},
        my_collection_id=my_collection,
        deck_id=deck_id,
    )


@pytest.fixture(autouse=True)
def no_scryfall_waiting(monkeypatch):
    """Keep the Scryfall limiter and 429 back-off from really sleeping in tests.

    tests/integrations/test_scryfall.py exercises the pacing with a fake clock.
    """
    from magic_collector.integrations import scryfall as scryfall_client

    monkeypatch.setattr(
        scryfall_client, "_limiter", scryfall_client.RateLimiter(sleep=lambda s: None)
    )
    monkeypatch.setattr(scryfall_client, "_sleep", lambda s: None)


class _FakeResponse:
    """Just enough of ``requests.Response`` for the Scryfall client."""

    def __init__(self, payload=None, status_code=200, raw=None):
        self._payload = payload
        self.status_code = status_code
        self.headers = {}
        self.raw = raw

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self):
        return self._payload


class FakeScryfall:
    """Fake Scryfall HTTP transport (patches ``requests.request`` / ``requests.get``).

    Configure what each endpoint answers; every request is recorded in
    ``calls`` as ``(method, url)``. A value can be a payload or a callable.
    """

    def __init__(self):
        self.calls = []
        self._sets = []
        self._set_cards = {}
        self._card = None
        self._collection = []
        self._bulk = None

    def sets(self, payloads):
        self._sets = payloads

    def set_cards(self, payloads):
        """Cards of every set: a list, or ``fn(set_code) -> list``."""
        self._set_cards = payloads

    def card(self, answer):
        """``GET /cards/<id>``: a payload, or ``fn(card_id) -> payload | None`` (None = 404)."""
        self._card = answer

    def collection(self, payloads):
        """``POST /cards/collection``: cards found (anything else is not_found)."""
        self._collection = payloads

    def bulk(self, cards):
        self._bulk = cards

    def _answer(self, method, url, **kwargs):
        import re

        self.calls.append((method, url))
        path = url.split("api.scryfall.com", 1)[-1]
        if path == "/sets":
            return _FakeResponse({"object": "list", "data": self._sets, "has_more": False})
        if path.startswith("/cards/search"):
            code = re.search(r"set:([^&]+)", path).group(1)
            cards = self._set_cards(code) if callable(self._set_cards) else self._set_cards
            return _FakeResponse({"object": "list", "data": cards, "has_more": False})
        if path == "/cards/collection":
            found = {c["id"]: c for c in self._collection} | {
                c["name"]: c for c in self._collection
            }
            wanted = kwargs["json"]["identifiers"]
            data, missing = [], []
            for ident in wanted:
                card = found.get(ident.get("id") or ident.get("name"))
                (data if card else missing).append(card or ident)
            return _FakeResponse({"object": "list", "data": data, "not_found": missing})
        if path.startswith("/cards/"):
            card_id = path.rsplit("/", 1)[-1]
            payload = self._card(card_id) if callable(self._card) else self._card
            return _FakeResponse(payload, 200 if payload else 404)
        if path == "/bulk-data":
            return _FakeResponse(
                {
                    "object": "list",
                    "data": [
                        {
                            "type": "default_cards",
                            "download_uri": "https://data.scryfall.io/default-cards/x.json",
                        }
                    ],
                }
            )
        return _FakeResponse({"object": "error"}, 404)

    def _download(self, url, **kwargs):
        self.calls.append(("GET", url))
        return _FakeResponse(self._bulk)


@pytest.fixture
def scryfall(monkeypatch):
    """Fake Scryfall transport: tests mock the HTTP boundary, not module functions."""
    from magic_collector.integrations import scryfall as scryfall_client

    fake = FakeScryfall()
    monkeypatch.setattr(scryfall_client.requests, "request", fake._answer)
    monkeypatch.setattr(scryfall_client.requests, "get", fake._download)
    return fake
