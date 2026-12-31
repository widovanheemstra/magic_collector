r"""Browser check of ticket 05: editing the deck list in the Svelte builder.

Run outside a sandbox that blocks Chromium (it needs macOS Mach ports):

    uv run --with playwright python .scratch/interactive-deckbuilder/browser-check/check_05.py \
      [path/to/chromium]

Covers checklist 1.5, 2.1, 2.4-2.6, 2.8, 2.10, 2.11, 5.1, 5.2 and 5.4 on a saved deck,
and save, rename and the leave guard (Cancel, Drop, Save) on a new deck, with the owner
decisions of ticket 05 (checklist.md). Not covered: row buttons on a new deck (they need
cards, which only the search of ticket 06 can add; its check covers them), the reload
prompt (beforeunload), and requests aborted on unmount.
"""

import json
import sys

from harness import BASE, Results, World
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

world = World()
r = Results()
console = []


def waits(step, msg):
    """Run a Playwright wait or expect; a timeout counts as FAIL instead of a crash."""
    try:
        step()
        r.check(True, msg)
    except (AssertionError, PlaywrightTimeout) as error:
        r.check(False, f"{msg} ({str(error).splitlines()[0]})")


FAKE = {"X-Check-Fake": "1"}  # marks the failures this check makes on purpose


def refuse(message):
    """A route handler that answers like a refusing server, once."""
    return lambda route: route.fulfill(
        status=400,
        content_type="application/json",
        headers=FAKE,
        body=json.dumps({"success": False, "message": message}),
    )


def see(locator, text, msg):
    """The locator shows exactly this text within 5 s."""
    try:
        expect(locator).to_have_text(text, timeout=5000)
        r.check(True, msg)
    except AssertionError:
        r.check(False, f"{msg} (shows {locator.all_inner_texts()!r})")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
    ctx = browser.new_context(service_workers="block")
    ctx.route("**/*", world.handle)
    page = ctx.new_page()
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
    page.on("dialog", lambda d: (console.append(f"dialog: {d.message}"), d.dismiss()))
    failed = []  # builder answers >= 400 that this check did not fake
    page.on(
        "response",
        lambda resp: (
            failed.append(f"{resp.status} {resp.url}")
            if resp.status >= 400 and "x-check-fake" not in resp.headers and "mc.test" in resp.url
            else None
        ),
    )

    meta = page.locator(".mc-db-meta")
    status = page.locator(".mc-db-saved")
    main_tab = page.get_by_role("tab", name="Main", exact=False)
    side_tab = page.get_by_role("tab", name="Sideboard", exact=False)

    def row(name):
        """The row of a card in the shown zone."""
        return page.locator("[role=tabpanel]:not([hidden]) .mc-db-row", has_text=name)

    def press(name, label):
        """Hover a row (its buttons show on hover) and press one of them."""
        row(name).hover()
        page.get_by_role("button", name=f"{label}{name}").click()

    # --- A saved deck ------------------------------------------------------------------
    page.goto(f"{BASE}/deck/1/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-row")
    page.evaluate("window.__mcNoReload = 1")
    see(status, "Saved", "1.5 saved deck says Saved")
    r.check(
        page.get_by_role("button", name="Save deck").count() == 0,
        "5.2 no Save button on a saved deck",
    )

    press("Ember Bolt", "One more ")
    see(row("Ember Bolt").locator(".mc-db-row-qty"), "5", "2.4 + sets Ember Bolt to 5")
    see(main_tab, "Main · 8", "2.4 Main tab total follows")
    see(meta, "standard · 9 cards · $7.25", "2.11 header line follows the change")
    r.check(
        world.query(
            "SELECT quantity FROM deck_cards WHERE deck_id=1 AND card_name='Ember Bolt' AND is_sideboard=0"
        )
        == [(5,)],
        "2.4 stored at once",
    )

    press("Ember Bolt", "One fewer ")
    see(row("Ember Bolt").locator(".mc-db-row-qty"), "4", "2.4 − sets Ember Bolt back to 4")
    see(meta, "standard · 8 cards · $7.00", "2.11 header line after −")

    press("Tide Caller", "Move to sideboard: ")
    see(main_tab, "Main · 5", "2.6 move: main total")
    see(side_tab, "Sideboard · 3", "2.6 move: sideboard total")
    r.check(row("Tide Caller").count() == 0, "2.6 the card left the main deck")
    side_tab.click()
    see(
        row("Tide Caller").locator(".mc-db-row-qty"),
        "2",
        "2.1/2.6 Tide Caller is in the sideboard with 2",
    )
    r.check(page.locator("[role=tabpanel]:not([hidden])").count() == 1, "2.1 one panel shown")
    press("Tide Caller", "Move to main deck: ")
    see(side_tab, "Sideboard · 1", "2.6 move back to the main deck")
    main_tab.click()

    press("Hybrid Sprite", "Remove ")
    r.check(
        world.query("SELECT COUNT(*) FROM deck_cards WHERE deck_id=1 AND card_name='Hybrid Sprite'")
        == [(0,)],
        "2.5 × removes the stored row",
    )
    see(main_tab, "Main · 6", "2.5 × updates the total")
    r.check(row("Hybrid Sprite").count() == 0, "2.5 the row is gone")

    press("Tide Caller", "One fewer ")
    see(row("Tide Caller").locator(".mc-db-row-qty"), "1", "2.4 Tide Caller down to 1")
    press("Tide Caller", "One fewer ")
    waits(
        lambda: expect(row("Tide Caller")).to_have_count(0, timeout=5000),
        "2.5 − to 0 removes the row",
    )
    r.check(page.evaluate("window.__mcNoReload === 1"), "2.10 no reload after any change")
    see(status, "Saved", "1.5 still Saved after the changes (stored at once)")

    # Failures show inline; nothing changes.
    page.route("**/deck/1/cards", refuse("Test refusal from the server"), times=1)
    press("Ember Bolt", "One more ")
    see(
        page.locator(".mc-update-status.is-error"),
        "Test refusal from the server",
        "2.8 the server's message shows inline",
    )
    see(row("Ember Bolt").locator(".mc-db-row-qty"), "4", "2.8 the row is unchanged")
    page.route("**/deck/1/cards", lambda route: route.abort(), times=1)
    press("Ember Bolt", "One more ")
    see(
        page.locator(".mc-update-status.is-error"),
        "Change failed, try again.",
        "2.8 a network error shows inline",
    )
    press("Ember Bolt", "One more ")
    waits(
        lambda: expect(page.locator(".mc-update-status")).to_have_count(0, timeout=5000),
        "2.8 the message goes away on the next change",
    )
    see(row("Ember Bolt").locator(".mc-db-row-qty"), "5", "2.8 the next change works")

    # Inline rename, stored at once.
    title = page.locator(".mc-db-title-row .title-button")
    title.click()
    field = page.get_by_label("Deck name")
    field.fill("Ignored name")
    field.press("Escape")
    see(title, "Test Burn", "5.1 Escape cancels")
    title.focus()
    page.keyboard.press(" ")
    waits(
        lambda: expect(page.get_by_label("Deck name")).to_be_visible(timeout=5000),
        "5.1 Space starts the rename",
    )
    page.get_by_label("Deck name").press("Escape")
    title.focus()
    page.keyboard.press("Enter")
    page.get_by_label("Deck name").fill("   ")
    page.get_by_label("Deck name").press("Enter")
    see(title, "Test Burn", "5.1 an empty name keeps the old one")
    title.click()
    page.get_by_label("Deck name").fill("Renamed Burn")
    page.get_by_label("Deck name").press("Enter")
    see(title, "Renamed Burn", "5.1 Enter keeps the new name")
    waits(
        lambda: expect(page).to_have_title("Renamed Burn - Magic Collector", timeout=5000),
        "5.1 the page title follows",
    )
    r.check(
        world.query("SELECT name FROM decks WHERE id=1") == [("Renamed Burn",)],
        "5.1 the rename is stored at once (owner decision)",
    )
    title.click()
    page.get_by_label("Deck name").fill("Blurred Burn")
    page.locator(".mc-db-meta").click()
    see(title, "Blurred Burn", "5.1 leaving the field keeps the new name")
    r.check(
        world.query("SELECT name FROM decks WHERE id=1") == [("Blurred Burn",)],
        "5.1 the rename on leaving the field is stored too",
    )
    see(status, "Saved", "1.5 still Saved after the rename")

    page.route("**/api/deck/1/rename", refuse("Test rename refusal"), times=1)
    title.click()
    page.get_by_label("Deck name").fill("Refused name")
    page.get_by_label("Deck name").press("Enter")
    see(
        page.locator(".mc-update-status.is-error"),
        "Test rename refusal",
        "2.8 a refused rename shows inline",
    )
    see(title, "Blurred Burn", "2.8 a refused rename keeps the stored name")

    page.click(".mc-breadcrumb a[href='/decks']")
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "5.4 a saved deck leaves at once")
    r.check(
        page.locator(".mc-leave-modal").is_hidden(), "5.4 a saved deck leaves without the guard"
    )

    # --- A new deck ----------------------------------------------------------------------
    page.goto(f"{BASE}/deck/new/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-title")
    see(status, "Not saved", "1.5 new deck says Not saved")
    title.click()
    page.get_by_label("Deck name").fill("Fresh deck")
    page.get_by_label("Deck name").press("Enter")
    see(title, "Fresh deck", "5.1 rename on a new deck")
    r.check(
        world.query("SELECT COUNT(*) FROM decks WHERE name='Fresh deck'") == [(0,)],
        "1.4 a new deck stores nothing before Save",
    )

    page.click(".mc-breadcrumb a[href='/decks']")
    modal = page.locator(".mc-leave-modal")
    waits(
        lambda: expect(modal).to_be_visible(timeout=5000), "5.4 leaving a new deck shows the guard"
    )
    modal.locator("[data-k=cancel]").click()
    r.check(modal.is_hidden() and "/deck/new/builder" in page.url, "5.4 Cancel stays on the page")

    page.route("**/api/deck/save_draft", lambda route: route.abort(), times=1)
    page.get_by_role("button", name="Save deck").click()
    see(
        page.locator(".mc-update-status.is-error"),
        "Saving failed, try again.",
        "2.8 a failed Save shows inline",
    )
    see(status, "Not saved", "5.2 a failed Save leaves the deck unsaved")
    r.check(
        world.query("SELECT COUNT(*) FROM decks WHERE name='Fresh deck'") == [(0,)],
        "5.2 a failed Save stores nothing",
    )

    page.get_by_role("button", name="Save deck").click()
    see(status, "Saved", "5.2 Save stores the new deck")
    saved = world.query("SELECT id FROM decks WHERE name='Fresh deck'")
    r.check(len(saved) == 1, "5.2 the deck is in the database once")
    if saved:
        waits(
            lambda: expect(page).to_have_url(f"{BASE}/deck/{saved[0][0]}/builder", timeout=5000),
            "5.2 the URL becomes the saved deck's",
        )
    r.check(
        page.get_by_role("button", name="Save deck").count() == 0,
        "5.2 the page acts as a saved deck",
    )
    page.click(".mc-breadcrumb a[href='/decks']")
    waits(
        lambda: page.wait_for_url("**/decks", timeout=5000), "5.4 a saved new deck leaves at once"
    )
    r.check(modal.is_hidden(), "5.4 a saved new deck leaves without the guard")

    # The guard's Drop leaves without storing anything.
    page.goto(f"{BASE}/deck/new/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-title")
    title.click()
    page.get_by_label("Deck name").fill("Dropped deck")
    page.get_by_label("Deck name").press("Enter")
    page.click(".mc-breadcrumb a[href='/decks']")
    waits(lambda: expect(modal).to_be_visible(timeout=5000), "5.4 the guard shows again")
    modal.locator("[data-k=discard]").click()
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "5.4 Drop leaves")
    r.check(
        world.query("SELECT COUNT(*) FROM decks WHERE name='Dropped deck'") == [(0,)],
        "5.4 Drop stores nothing",
    )

    # The guard's Save button stores the deck and then leaves.
    page.goto(f"{BASE}/deck/new/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-title")
    page.click(".mc-breadcrumb a[href='/decks']")
    waits(
        lambda: expect(modal).to_be_visible(timeout=5000),
        "5.4 the guard shows for an untouched new deck",
    )
    modal.locator("[data-k=save]").click()
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "5.4 guard Save then leaves")
    r.check(
        world.query("SELECT COUNT(*) FROM decks WHERE name='Untitled deck'") == [(1,)],
        "5.2/5.4 guard Save stores the deck, then leaves",
    )

    r.check(not failed, f"no builder answer failed except the faked ones ({failed})")
    csp = [c for c in console if "Content Security Policy" in c or "Refused" in c]
    r.check(not csp, f"no CSP violations ({len(csp)})")
    errors = [
        c
        for c in console
        if c.startswith(("error", "pageerror", "dialog")) and "Failed to load resource" not in c
    ]
    r.check(not errors, f"no console errors and no alert() ({len(errors)})")
    for c in console:
        print("     console:", c)
    browser.close()
r.finish()
