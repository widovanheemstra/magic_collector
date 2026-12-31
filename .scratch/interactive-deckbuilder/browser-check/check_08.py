r"""Browser check of ticket 08: the cut-over, then every earlier check on the real routes.

Run outside a sandbox that blocks Chromium (it needs macOS Mach ports):

    uv run --with playwright python .scratch/interactive-deckbuilder/browser-check/check_08.py \
      [path/to/chromium]

First the cut-over itself: every way into the builder (the deck list, its New deck tile,
the sidebar's Deck Builder item, `/deck/<id>/edit`, a card's "Back to Deck" link) opens
the Svelte builder on `/deck/<id>` or `/deck/new`, the sidebar marks Deck Builder, the
temporary `/builder` routes answer 404, and no page loads the old `pages/deck-view.js`.
Then it runs check_04 to check_07 (now on `/deck/<id>` and `/deck/new`), which cover the
browser items of the checklist; the summary lists each.
"""

import re
import subprocess
import sys
from pathlib import Path

from harness import BASE, Results, World
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parent
world = World()
r = Results()
console = []
requested = []


def waits(step, msg):
    """Run a Playwright wait or expect; a timeout counts as FAIL instead of a crash."""
    try:
        step()
        r.check(True, msg)
    except (AssertionError, PlaywrightTimeout) as error:
        r.check(False, f"{msg} ({str(error).splitlines()[0]})")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
    ctx = browser.new_context(service_workers="block")
    ctx.route("**/*", world.handle)
    page = ctx.new_page()
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
    page.on("request", lambda req: requested.append(req.url))
    title = page.locator(".mc-db-title-row .title-button")
    status = page.locator(".mc-db-saved")
    leave = page.locator(".mc-leave-modal")

    def builder(label, url, name, rows=True):
        """The Svelte builder is mounted on this URL with this deck."""
        waits(lambda: expect(page).to_have_url(re.compile(url), timeout=5000), f"{label}: URL")
        selector = "#deckBuilderRoot .mc-db-row" if rows else "#deckBuilderRoot .mc-db-title"
        waits(lambda: page.wait_for_selector(selector, timeout=5000), f"{label}: builder mounted")
        waits(lambda: expect(title).to_have_text(name, timeout=5000), f"{label}: title {name}")
        r.check(page.locator("#deck-data").count() == 0, f"{label}: no old page data block")

    def spa(label):
        """The last step was an SPA swap, not a full load."""
        r.check(page.evaluate("window.__mcSpaMarker === 1"), f"{label}: SPA swap")

    page.goto(f"{BASE}/decks")
    page.evaluate("window.__mcSpaMarker = 1")
    page.click(".mc-deck-card[href='/deck/1']")
    builder("deck list tile", r"/deck/1$", "Test Burn")
    spa("deck list tile")
    waits(lambda: expect(status).to_have_text("Saved", timeout=5000), "saved deck says Saved")
    active = page.locator(".mc-sidebar .mc-nav-item.is-active")
    waits(
        lambda: expect(active).to_contain_text("Deck Builder", timeout=5000),
        "the sidebar marks Deck Builder on a saved deck",
    )

    page.locator(".mc-sidebar .mc-nav-item", has_text="Deck Builder").click()
    builder("sidebar Deck Builder", r"/deck/new$", "Untitled deck", rows=False)
    spa("sidebar Deck Builder")
    waits(lambda: expect(status).to_have_text("Not saved", timeout=5000), "new deck: Not saved")
    waits(
        lambda: expect(active).to_contain_text("Deck Builder", timeout=5000),
        "the sidebar marks Deck Builder on a new deck",
    )

    page.click(".mc-breadcrumb a[href='/decks']")
    waits(lambda: expect(leave).to_be_visible(timeout=5000), "leaving a new deck asks first")
    leave.locator("[data-k=discard]").click()
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "Drop leaves the new deck")
    r.check(world.query("SELECT COUNT(*) FROM decks") == [(1,)], "a dropped new deck is not stored")

    page.click(".mc-deck-card-new")
    builder("New deck tile", r"/deck/new$", "Untitled deck", rows=False)
    spa("New deck tile")

    # Chromium follows a redirect that page.route fulfilled outside the routing (a real
    # DNS lookup of mc.test), so the redirect is checked in-process and its target opened.
    moved = world.client.get("/deck/1/edit")
    target = moved.headers.get("Location", "")
    r.check(moved.status_code == 302 and target == "/deck/1", f"/deck/1/edit redirects ({target})")
    page.goto(f"{BASE}{target}")
    builder("/deck/1/edit's target", r"/deck/1$", "Test Burn")

    page.goto(f"{BASE}/card/c1?from=deck&deck_id=1")
    page.evaluate("window.__mcSpaMarker = 1")
    page.get_by_role("link", name="Back to Deck").click()
    builder("a card's Back to Deck", r"/deck/1$", "Test Burn")

    page.goto(f"{BASE}/card/c1")
    page.evaluate("window.__mcSpaMarker = 1")
    page.locator(".mc-deck-uses a", has_text="Test Burn").click()
    builder("a card's Used in decks link", r"/deck/1$", "Test Burn")
    spa("a card's Used in decks link")

    for old in ("/deck/1/builder", "/deck/new/builder"):
        answer = page.goto(f"{BASE}{old}")
        r.check(answer is not None and answer.status == 404, f"{old} is gone (404)")

    old_script = [u for u in requested if "deck-view.js" in u]
    r.check(not old_script, f"no page loaded the old deck-view.js ({old_script})")
    csp = [c for c in console if "Content Security Policy" in c or "Refused" in c]
    r.check(not csp, f"no CSP violations ({csp})")
    errors = [
        c
        for c in console
        if c.startswith(("error", "pageerror")) and "404" not in c  # the two old routes
    ]
    r.check(not errors, f"no console errors ({errors})")
    browser.close()

# The earlier checks, each with its own throwaway database, on the routes after cut-over.
for script in ("check_04.py", "check_05.py", "check_06.py", "check_07.py"):
    print(f"\n=== {script} ===", flush=True)
    done = subprocess.run([sys.executable, str(HERE / script), *sys.argv[1:]], check=False)  # noqa: S603
    r.check(done.returncode == 0, f"{script} passed")

r.finish()
