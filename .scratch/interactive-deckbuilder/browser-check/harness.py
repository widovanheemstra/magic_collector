"""Shared set-up of the deck builder browser checks (tickets 05 onward).

A throwaway database in a temp folder (never magic_collector.db) with one seeded
deck, the Flask app answering every request to http://mc.test in-process
(page.route, so no port is opened), a stub for Scryfall SVGs, and the result
printer. Run the checks outside a sandbox that blocks Chromium; see check_05.py.
"""

import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from magic_collector import create_app
from magic_collector.config import Settings
from magic_collector.migrate import upgrade_database

BASE = "http://mc.test"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13"><circle cx="6" cy="6" r="6"/></svg>'

SEED_CARDS = """
INSERT INTO sets (id, code, name) VALUES ('s1','tst','Test Set');
INSERT INTO cards (id,name,mana_cost,cmc,type_line,colors,color_identity,set_id,set_code,collector_number,prices,legalities) VALUES
 ('c1','Ember Bolt','{R}',1,'Instant','["R"]','["R"]','s1','tst','1','{"usd":"0.25","eur":"0.20"}','{"standard":"legal"}'),
 ('c2','Tide Caller','{1}{U}',2,'Creature — Merfolk','["U"]','["U"]','s1','tst','2','{"usd":"1.50","eur":"1.20"}','{"standard":"legal"}'),
 ('c3','Steel Guardian','{3}',3,'Artifact Creature — Golem','[]','[]','s1','tst','3','{"usd":"3.00"}','{"standard":"legal"}'),
 ('c4','Hybrid Sprite','{W/U}{W/U}',2,'Creature — Faerie','["W","U"]','["W","U"]','s1','tst','4','{}','{"standard":"legal"}');
"""


class World:
    """The app, its database and the seeded deck (id 1: "Test Burn")."""

    def __init__(self):
        """Build the database, seed it and create the app."""
        folder = Path(tempfile.mkdtemp(prefix="mc-browser-check-"))
        self.db_path = folder / "mc.db"
        url = f"sqlite:///{self.db_path}"
        upgrade_database(url)
        app = create_app(
            Settings(
                _env_file=None,
                database_url=url,
                instance_dir=str(folder / "instance"),
                upload_dir=str(folder / "uploads"),
                auth_mode="local-single-user",
                secret_key="browsercheck-not-secret",  # noqa: S106 - throwaway app
                rate_limit_enabled=False,
            )
        )
        self.client = app.test_client()
        self.client.get("/decks")  # creates the built-in local user
        with closing(sqlite3.connect(self.db_path)) as conn:
            owner = conn.execute("SELECT id FROM users").fetchone()[0]
            conn.executescript(SEED_CARDS)
            conn.execute(
                "INSERT INTO decks (id, name, format, owner_id) VALUES (1, 'Test Burn', 'standard', ?)",
                (owner,),
            )
            conn.executemany(
                "INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) VALUES (1, ?, ?, ?)",
                [
                    ("Ember Bolt", 4, 0),
                    ("Tide Caller", 2, 0),
                    ("Hybrid Sprite", 1, 0),
                    ("Steel Guardian", 1, 1),
                ],
            )
            conn.commit()

    def scryfall_offline(self):
        """Make every Scryfall API call answer 404 in-process, so a check never reaches it."""
        from magic_collector.integrations import scryfall as scryfall_client

        class NotFound:
            status_code = 404
            headers: dict = {}

            def json(self):
                return {"object": "error"}

            def raise_for_status(self):
                raise scryfall_client.requests.HTTPError("HTTP 404", response=self)

        scryfall_client.requests.request = lambda *a, **k: NotFound()
        scryfall_client._limiter = scryfall_client.RateLimiter(sleep=lambda s: None)

    def add_deck_row(self, deck_id, name, quantity, is_sideboard=False):
        """Put a row in a seeded deck (a name need not be in the catalog)."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) VALUES (?, ?, ?, ?)",
                (deck_id, name, quantity, int(is_sideboard)),
            )
            conn.commit()

    def own(self, card_id, quantity):
        """Put copies of a seeded card (c1..c4) in the local user's collection."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            owner = conn.execute("SELECT id FROM users").fetchone()[0]
            conn.execute(
                "INSERT INTO user_collection (card_id, quantity, owner_id) VALUES (?, ?, ?)",
                (card_id, quantity, owner),
            )
            conn.commit()

    def execute(self, sql, *args):
        """Change the check's database (set-up only)."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(sql, args)
            conn.commit()

    def query(self, sql, *args):
        """Rows of a read-only query on the check's database."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            return conn.execute(sql, args).fetchall()

    def handle(self, route):
        """Answer a browser request from the in-process app (or a stub, or abort)."""
        req = route.request
        url = urlsplit(req.url)
        if url.hostname == "svgs.scryfall.io":
            return route.fulfill(status=200, body=SVG, headers={"Content-Type": "image/svg+xml"})
        if url.hostname != "mc.test":
            return route.abort()
        path = url.path + ("?" + url.query if url.query else "")
        headers = {
            k: v for k, v in req.headers.items() if k.lower() not in ("host", "content-length")
        }
        resp = self.client.open(
            path, method=req.method, headers=headers, data=req.post_data_buffer, base_url=BASE
        )
        hdrs = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
        route.fulfill(status=resp.status_code, headers=hdrs, body=resp.get_data())


class Results:
    """Prints ok/FAIL per check and the summary; exit code 1 on any failure."""

    def __init__(self):
        """No failures yet."""
        self.problems = []

    def check(self, cond, msg):
        """Print one result and remember a failure."""
        print(("ok   " if cond else "FAIL ") + msg)
        if not cond:
            self.problems.append(msg)

    def finish(self):
        """Print the summary and exit."""
        print("PROBLEMS:", self.problems if self.problems else "none")
        sys.exit(1 if self.problems else 0)
