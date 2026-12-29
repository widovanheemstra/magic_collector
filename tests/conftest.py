"""Test harness: drive the app end to end through the Flask test client.

The pattern (see Agents.md > Testing):

* ``DATABASE`` points app.py at a throwaway SQLite file *before* ``app`` is
  imported — app.py reads the variable once at import time, and
  ``load_dotenv()`` never overrides variables that are already set.
* Elasticsearch is unreachable by configuration (nothing listens on port 1),
  so ``/search`` always exercises the SQLite path no matter what runs locally.
* Every test starts from an empty database: the autouse ``fresh_db`` fixture
  wipes every table found in ``sqlite_master`` and re-runs ``init_db()``
  (which recreates My Collection).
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

# --- Environment isolation: must happen before `app` is imported. ---------

_TMP_DIR = tempfile.mkdtemp(prefix='magic_collector_tests_')
atexit.register(shutil.rmtree, _TMP_DIR, ignore_errors=True)

os.environ['DATABASE'] = os.path.join(_TMP_DIR, 'test.db')
# Nothing listens on port 1: keeps tests off any local Elasticsearch cluster.
os.environ['ELASTICSEARCH_HOST'] = '127.0.0.1'
os.environ['ELASTICSEARCH_PORT'] = '1'
os.environ['ELASTICSEARCH_USE_SSL'] = 'false'

import app as app_module  # noqa: E402  (import must follow the env setup)

DATABASE = os.environ['DATABASE']
_REAL_DB = os.path.join(os.path.dirname(os.path.abspath(app_module.__file__)), 'magic_collector.db')

assert app_module.DATABASE == DATABASE, 'DATABASE env var was not picked up at import time'
assert os.path.abspath(app_module.DATABASE) != os.path.abspath(_REAL_DB), \
    'tests must never point at the real database'

_TABLES_WIPED = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"


def connect():
    """Open the test database with rows accessible by column name."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def _insert(table, row):
    """Insert one row built from a {column: value} dict."""
    with closing(connect()) as conn:
        cols = ', '.join(row)
        marks = ', '.join('?' for _ in row)
        conn.execute(f'INSERT INTO {table} ({cols}) VALUES ({marks})', tuple(row.values()))
        conn.commit()


@pytest.fixture(autouse=True)
def fresh_db():
    """Empty database + full schema (My Collection recreated by init_db)."""
    with closing(connect()) as conn:
        tables = [r[0] for r in conn.execute(_TABLES_WIPED)]
        for table in tables:
            conn.execute(f'DELETE FROM {table}')
        conn.commit()
    app_module.init_db()
    yield


@pytest.fixture
def client(monkeypatch):
    """Flask test client driving the app end to end."""
    monkeypatch.setitem(app_module.app.config, 'TESTING', True)
    return app_module.app.test_client()


@pytest.fixture
def db():
    """Connection to the test database, for asserting resulting database state."""
    conn = connect()
    yield conn
    conn.close()


class Seed:
    """Insert fixture rows using the schema and JSON shapes the app expects."""

    def set(self, code='tst', name='Test Set', **overrides):
        row = {
            'id': code.upper(), 'code': code, 'name': name, 'set_type': 'core',
            'released_at': '2021-05-01', 'card_count': 0, 'digital': 0,
            'foil_only': 0, 'nonfoil_only': 0,
        }
        row.update(overrides)
        _insert('sets', row)
        return row['code']

    def card(self, name, set_code='tst', collector_number='1', keywords=None, **overrides):
        """Insert one card; JSON columns accept Python objects or raw strings.

        `keywords` inserts keyword-ability rows into card_keywords (used by the
        structured abilities search). When omitted, no rows exist and search
        falls back to oracle text for legacy cards.
        """
        with closing(connect()) as conn:
            set_row = conn.execute('SELECT name FROM sets WHERE code = ?', (set_code,)).fetchone()
        set_name = set_row['name'] if set_row else set_code

        json_defaults = {
            'colors': [], 'color_identity': [], 'legalities': {}, 'games': ['paper'],
            'finishes': ['nonfoil', 'foil'],
            'prices': {'usd': '1.00', 'eur': '0.90', 'usd_foil': '2.00', 'eur_foil': '1.80'},
            'related_uris': {}, 'purchase_uris': {}, 'image_uris': {}, 'card_faces': [],
        }
        row = {
            'id': f'{set_code}-{re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")}',
            'name': name, 'mana_cost': '', 'cmc': 0, 'type_line': 'Card',
            'oracle_text': '', 'power': None, 'toughness': None,
            'set_id': set_code, 'set_code': set_code, 'set_name': set_name,
            'collector_number': collector_number, 'rarity': 'common',
            'artist': 'Test Artist', 'border_color': 'black', 'frame': '2015',
            'reserved': 0, 'foil': 1, 'nonfoil': 1, 'oversized': 0, 'promo': 0,
            'reprint': 0, 'variation': 0, 'full_art': 0, 'textless': 0,
            'booster': 1, 'story_spotlight': 0, 'edhrec_rank': None, 'penny_rank': None,
        }
        row.update({k: json.dumps(v) for k, v in json_defaults.items()})
        for key, value in overrides.items():
            if key in json_defaults and not isinstance(value, str):
                value = json.dumps(value)
            row[key] = value

        _insert('cards', row)
        if keywords:
            with closing(connect()) as conn:
                for keyword in keywords:
                    conn.execute(
                        'INSERT OR IGNORE INTO card_keywords (card_id, keyword) VALUES (?, ?)',
                        (row['id'], keyword),
                    )
                conn.commit()
        return row['id']

    def binder(self, name):
        """Create a custom binder (hand-picked selection); returns its id."""
        with closing(connect()) as conn:
            conn.execute('INSERT INTO collection_groups (name) VALUES (?)', (name,))
            conn.commit()
            return conn.execute('SELECT last_insert_rowid()').fetchone()[0]

    def my_collection(self):
        """Id of My Collection, the pool row init_db() creates."""
        with closing(connect()) as conn:
            return conn.execute(
                "SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'"
            ).fetchone()[0]

    def quantity(self, card_id, quantity, is_foil=False, group_id=None):
        """Add `quantity` copies of a card to the pool (foil/non-foil split).

        My Collection is the default target. When `group_id` names a custom
        binder, the row also becomes a member of that binder — ownership itself
        is still recorded once in the pool.
        """
        with closing(connect()) as conn:
            if group_id is None:
                group_id = conn.execute(
                    "SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'"
                ).fetchone()['id']
            conn.execute(
                'INSERT INTO user_collection (card_id, quantity, is_foil) '
                'VALUES (?, ?, ?) '
                'ON CONFLICT(card_id, is_foil) '
                'DO UPDATE SET quantity = quantity + excluded.quantity',
                (card_id, quantity, int(is_foil)),
            )
            group_row = conn.execute(
                'SELECT set_code, name FROM collection_groups WHERE id = ?', (group_id,)
            ).fetchone()
            if group_row and group_row['set_code'] is None and group_row['name'] != 'My Collection':
                conn.execute(
                    'INSERT OR IGNORE INTO binder_cards (group_id, card_id) VALUES (?, ?)',
                    (group_id, card_id),
                )
            conn.commit()

    def deck(self, name, main=(), sideboard=(), format='standard', description=''):
        """Create a deck with main/sideboard card rows; returns the deck id.

        Card entries are (name, quantity) tuples or plain names (quantity 1).
        """
        with closing(connect()) as conn:
            conn.execute(
                'INSERT INTO decks (name, description, format) VALUES (?, ?, ?)',
                (name, description, format),
            )
            deck_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
            for entries, is_sideboard in ((main, 0), (sideboard, 1)):
                for entry in entries:
                    card_name, qty = entry if isinstance(entry, tuple) else (entry, 1)
                    conn.execute(
                        'INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) '
                        'VALUES (?, ?, ?, ?)',
                        (deck_id, card_name, qty, is_sideboard),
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
    tst = seed.set('tst', 'Test Set')
    xyz = seed.set('xyz', 'Other Set', set_type='expansion', released_at='2022-07-15')

    ember = seed.card(
        'Ember Bolt', set_code=tst, collector_number='1', mana_cost='{R}', cmc=1,
        type_line='Instant', oracle_text='Ember Bolt deals 3 damage to any target.',
        colors=['R'], color_identity=['R'], rarity='common',
        prices={'usd': '0.25', 'eur': '0.20', 'usd_foil': '1.00', 'eur_foil': '0.90'},
    )
    tide = seed.card(
        'Tide Caller', set_code=xyz, collector_number='17', mana_cost='{1}{U}', cmc=2,
        type_line='Creature — Merfolk Wizard', power='2', toughness='1',
        oracle_text='Islandwalk', colors=['U'], color_identity=['U'], rarity='uncommon',
        prices={'usd': '1.50', 'eur': '1.20', 'usd_foil': '3.00', 'eur_foil': '2.40'},
    )
    steel = seed.card(
        'Steel Guardian', set_code=tst, collector_number='42', mana_cost='{3}', cmc=3,
        type_line='Artifact Creature — Golem', power='2', toughness='4',
        oracle_text='Vigilance', colors=[], color_identity=[], rarity='rare',
        prices={'usd': '3.00', 'eur': '2.60', 'usd_foil': '5.00', 'eur_foil': '4.40'},
    )

    my_collection = seed.my_collection()
    favorites = seed.binder('Favorites')

    seed.quantity(ember, 3)                      # My Collection, non-foil
    seed.quantity(ember, 1, is_foil=True)        # My Collection, foil
    seed.quantity(steel, 1)                      # My Collection, non-foil
    seed.quantity(tide, 2, group_id=favorites)   # Favorites, non-foil

    deck_id = seed.deck(
        'Test Burn',
        main=[('Ember Bolt', 4), ('Tide Caller', 2)],
        sideboard=[('Steel Guardian', 1)],
        format='standard',
    )

    return SimpleNamespace(
        set_codes={'tst': tst, 'xyz': xyz},
        card_ids={'ember': ember, 'tide': tide, 'steel': steel},
        binder_ids={'favorites': favorites},
        my_collection_id=my_collection,
        deck_id=deck_id,
    )


@pytest.fixture(autouse=True)
def no_scryfall_waiting(monkeypatch):
    """Keep the Scryfall limiter and 429 back-off from really sleeping in tests.

    tests/test_scryfall_client.py exercises the pacing with a fake clock.
    """
    import scryfall_client
    monkeypatch.setattr(scryfall_client, '_limiter', scryfall_client.RateLimiter(sleep=lambda s: None))
    monkeypatch.setattr(scryfall_client, '_sleep', lambda s: None)
