"""Browser check of the Svelte deck builder (ticket 04 of interactive-deckbuilder).

Self-contained: builds a throwaway database in a temp folder (never
magic_collector.db), seeds one deck, and answers every request to http://mc.test
in-process with the Flask test client (page.route), so no port is opened.
Scryfall SVGs get a local stub; nothing leaves the machine.

Run outside a sandbox that blocks Chromium (it needs macOS Mach ports):

    SSL_CERT_FILE=$(uv run python -c "import certifi; print(certifi.where())") \
      uv run --with playwright python .scratch/interactive-deckbuilder/browser-check/check_04.py \
      [path/to/chromium]

Without a path it uses Playwright's own Chromium (`uv run --with playwright playwright install chromium`).
"""

import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from magic_collector import create_app
from magic_collector.config import Settings
from magic_collector.migrate import upgrade_database

W = Path(tempfile.mkdtemp(prefix="mc-browser-check-"))
DB = W / "mc.db"
upgrade_database(f"sqlite:///{DB}")
app = create_app(
    Settings(
        _env_file=None,
        database_url=f"sqlite:///{DB}",
        instance_dir=str(W / "instance"),
        upload_dir=str(W / "uploads"),
        auth_mode="local-single-user",
        secret_key="browsercheck-not-secret",  # noqa: S106 - throwaway app
        rate_limit_enabled=False,
    )
)
flask_client = app.test_client()
flask_client.get("/decks")  # creates the built-in local user

with closing(sqlite3.connect(DB)) as conn:
    owner = conn.execute("SELECT id FROM users").fetchone()[0]
    conn.executescript("""
INSERT INTO sets (id, code, name) VALUES ('s1','tst','Test Set');
INSERT INTO cards (id,name,mana_cost,cmc,type_line,colors,color_identity,set_id,set_code,collector_number,prices,legalities) VALUES
 ('c1','Ember Bolt','{R}',1,'Instant','["R"]','["R"]','s1','tst','1','{"usd":"0.25","eur":"0.20"}','{"standard":"legal"}'),
 ('c2','Tide Caller','{1}{U}',2,'Creature — Merfolk','["U"]','["U"]','s1','tst','2','{"usd":"1.50","eur":"1.20"}','{"standard":"legal"}'),
 ('c3','Steel Guardian','{3}',3,'Artifact Creature — Golem','[]','[]','s1','tst','3','{"usd":"3.00"}','{"standard":"legal"}'),
 ('c4','Hybrid Sprite','{W/U}{W/U}',2,'Creature — Faerie','["W","U"]','["W","U"]','s1','tst','4','{}','{"standard":"legal"}');
""")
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

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13"><circle cx="6" cy="6" r="6"/></svg>'


def handle(route):
    """Answer a browser request from the in-process app (or a stub, or abort)."""
    req = route.request
    url = urlsplit(req.url)
    if url.hostname == "svgs.scryfall.io":
        return route.fulfill(status=200, body=SVG, headers={"Content-Type": "image/svg+xml"})
    if url.hostname != "mc.test":
        return route.abort()
    path = url.path + ("?" + url.query if url.query else "")
    headers = {k: v for k, v in req.headers.items() if k.lower() not in ("host", "content-length")}
    resp = flask_client.open(
        path,
        method=req.method,
        headers=headers,
        data=req.post_data_buffer,
        base_url="http://mc.test",
    )
    hdrs = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
    route.fulfill(status=resp.status_code, headers=hdrs, body=resp.get_data())


problems, console = [], []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
    ctx = browser.new_context(service_workers="block")
    ctx.route("**/*", handle)
    page = ctx.new_page()
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
    cdp = ctx.new_cdp_session(page)

    def listeners(expr):
        """(own listeners, mc:page-leave listeners) of the object the expression gives.

        depth 0: only the object itself, not the listeners of nodes below it.
        """
        obj = cdp.send("Runtime.evaluate", {"expression": expr})["result"]["objectId"]
        ls = cdp.send("DOMDebugger.getEventListeners", {"objectId": obj, "depth": 0})["listeners"]
        return len(ls), sum(1 for item in ls if item["type"] == "mc:page-leave")

    def check(cond, msg):
        """Print one result and remember a failure."""
        print(("ok   " if cond else "FAIL ") + msg)
        if not cond:
            problems.append(msg)

    page.goto("http://mc.test/deck/1/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-row")
    main_rows = page.locator("[role=tabpanel]:not([hidden]) .mc-db-row")
    check(main_rows.count() == 3, f"full load: 3 main rows shown ({main_rows.count()})")
    texts = main_rows.all_inner_texts()
    print("     rows:", [t.replace("\n", " | ") for t in texts])
    check(
        any("Ember Bolt" in t and "$1.00" in t for t in texts), "Ember Bolt 4 × $0.25 shows $1.00"
    )
    check(any("Hybrid Sprite" in t and "—" in t for t in texts), "unpriced card shows —")
    check(
        page.locator("img.mc-mana[alt='{W/U}']").count() == 2,
        "hybrid mana symbols render as two images",
    )
    meta = page.inner_text(".mc-db-meta")
    check(meta == "standard · 8 cards · $7.00", f"meta line: {meta!r}")
    page.click("text=Sideboard · 1")
    side = page.locator("[role=tabpanel]:not([hidden]) .mc-db-row").all_inner_texts()
    check(
        len(side) == 1 and "Steel Guardian" in side[0] and "$3.00" in side[0],
        f"sideboard tab: {side}",
    )
    check(page.locator("[role=tabpanel]:not([hidden])").count() == 1, "one panel visible")
    page.click("text=Main · 7")
    base_doc = listeners("document")
    print(f"     document listeners after the first mount: {base_doc}")
    check(base_doc[1] == 1, "one mc:page-leave listener while mounted")
    # Survives SPA swaps only: a silent fallback to a full load would drop it.
    page.evaluate("window.__mcSpaMarker = 1")

    def remember_root():
        """Keep a handle on the current mount element across the swap."""
        page.evaluate("window.__mcOldRoot = document.getElementById('deckBuilderRoot')")

    def old_root_emptied(label):
        """unmount() removes the component's DOM; a leaked instance keeps it in the old root."""
        # Not wait_for_function: a string predicate is polled through eval(), which
        # the app's CSP (no 'unsafe-eval') rightly refuses once it has to poll.
        page.wait_for_selector("#deckBuilderRoot", state="detached")
        check(page.evaluate("window.__mcSpaMarker === 1"), f"{label}: SPA swap, not a full load")
        left = page.evaluate("window.__mcOldRoot.childElementCount")
        check(left == 0, f"{label}: the old builder was unmounted ({left} nodes left)")

    def builder_again(label):
        """The builder is shown again, once, with the same document listeners."""
        page.wait_for_selector("#deckBuilderRoot .mc-db-row")
        check(page.evaluate("window.__mcSpaMarker === 1"), f"{label}: SPA swap, not a full load")
        again = listeners("document")
        check(again == base_doc, f"{label}: document listeners {again} == {base_doc}")
        check(page.locator("#spaContent .mc-db-head").count() == 1, f"{label}: one builder shown")

    for i in range(5):
        remember_root()
        page.click(".mc-breadcrumb a[href='/decks']")
        page.wait_for_url("**/decks")
        old_root_emptied(f"round {i + 1}, link away")
        page.evaluate("window.spaNavigate('/deck/1/builder')")
        builder_again(f"round {i + 1}, back by SPA link")

    # Back and forward go through popstate, which skips the leave-page guard.
    remember_root()
    page.go_back()
    page.wait_for_url("**/decks")
    old_root_emptied("history back")
    page.go_forward()
    builder_again("history forward")

    page.goto("http://mc.test/deck/new/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-title")
    check(page.inner_text(".mc-db-title") == "Untitled deck", "new deck title")
    check(
        "No cards in the main deck yet." in page.inner_text("#deckBuilderRoot"),
        "new deck empty text",
    )
    check(page.locator(".mc-db-row").count() == 0, "new deck has no rows")
    csp = [c for c in console if "Content Security Policy" in c or "Refused" in c]
    check(not csp, f"no CSP violations ({len(csp)})")
    errors = [c for c in console if c.startswith(("error", "pageerror"))]
    check(not errors, f"no console errors ({len(errors)})")
    for c in console:
        print("     console:", c)
    browser.close()
print("PROBLEMS:", problems if problems else "none")
sys.exit(1 if problems else 0)
