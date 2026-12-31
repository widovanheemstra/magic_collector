r"""Browser check of ticket 06: the card search panels in the Svelte builder.

Run outside a sandbox that blocks Chromium (it needs macOS Mach ports):

    uv run --with playwright python .scratch/interactive-deckbuilder/browser-check/check_06.py \
      [path/to/chromium]

Covers checklist 3.1-3.3, 3.4 (owner decision: "+ Main" adds one copy), 3.5, 3.6 (the
autocomplete now works) and 3.7, on a saved and a new deck; adding never reloads the page
or asks "Leave site?". Carried from ticket 05: +, -, move and remove on a new deck's rows,
and Save with cards. Not covered: the 180 ms debounce timing itself.
"""

import re
import sys

from harness import BASE, Results, World
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

world = World()
world.own("c1", 3)  # Ember Bolt: "Have 3"; the other cards are "Missing"
r = Results()
console = []


def waits(step, msg):
    """Run a Playwright wait or expect; a timeout counts as FAIL instead of a crash."""
    try:
        step()
        r.check(True, msg)
    except (AssertionError, PlaywrightTimeout) as error:
        r.check(False, f"{msg} ({str(error).splitlines()[0]})")


def see(locator, text, msg):
    """The locator shows this text (a string, or a compiled regex) within 5 s."""
    waits(lambda: expect(locator).to_have_text(text, timeout=5000), msg)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
    ctx = browser.new_context(service_workers="block")
    ctx.route("**/*", world.handle)
    page = ctx.new_page()
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    failed = []
    page.on(
        "response",
        lambda resp: (
            failed.append(f"{resp.status} {resp.url}")
            if resp.status >= 400 and "x-check-fake" not in resp.headers and "mc.test" in resp.url
            else None
        ),
    )
    advanced_requests = []
    page.on(
        "request",
        lambda req: (
            advanced_requests.append(req.url) if "/api/deck_advanced_search" in req.url else None
        ),
    )

    search = page.get_by_label("Search cards to add")
    results = page.locator(".mc-db-add .mc-db-results")
    main_tab = page.get_by_role("tab", name="Main", exact=False)
    side_tab = page.get_by_role("tab", name="Sideboard", exact=False)
    meta = page.locator(".mc-db-meta")
    status = page.locator(".mc-db-saved")

    def row(name):
        """The row of a card in the shown zone."""
        return page.locator("[role=tabpanel]:not([hidden]) .mc-db-row", has_text=name)

    def result(name):
        """A quick-search result."""
        return results.locator(".mc-db-result", has_text=name)

    def press(name, label):
        """Hover a deck row (its buttons show on hover) and press one of them."""
        row(name).hover()
        page.get_by_role("button", name=f"{label}{name}").click()

    # --- Quick search on a saved deck --------------------------------------------------
    page.goto(f"{BASE}/deck/1/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-row")
    page.evaluate("window.__mcNoReload = 1")

    search.fill("E")
    page.wait_for_timeout(400)
    r.check(results.locator(".mc-db-result").count() == 0, "3.1 one character does not search")
    r.check(
        page.locator("#deckBuilderCardNames option").count() == 0, "3.6 no names for one character"
    )
    search.fill("Em")
    waits(
        lambda: expect(result("Ember Bolt")).to_be_visible(timeout=5000),
        "3.1 two characters search",
    )
    see(result("Ember Bolt").locator(".mc-db-result-own"), "Have 3", "3.3 a result says Have N")
    r.check(result("Ember Bolt").locator("img.mc-mana[alt='{R}']").count() == 1, "3.3 mana symbols")
    waits(
        lambda: expect(
            page.locator("#deckBuilderCardNames option[value='Ember Bolt']")
        ).to_have_count(1, timeout=5000),
        "3.6 the autocomplete offers the name (fixed)",
    )

    search.fill("E")
    waits(
        lambda: expect(page.locator("#deckBuilderCardNames option")).to_have_count(0, timeout=5000),
        "3.6 the names clear when the text gets shorter than 2 characters",
    )
    search.fill("Ti")
    waits(
        lambda: expect(result("Tide Caller")).to_be_visible(timeout=5000),
        "3.2 Owned first lists unowned cards too",
    )
    see(
        result("Tide Caller").locator(".mc-db-result-own"),
        "Missing",
        "3.3 an unowned result says Missing",
    )
    page.get_by_role("button", name="Owned only").click()
    waits(
        lambda: expect(page.get_by_role("button", name="Owned only")).to_have_attribute(
            "aria-pressed", "true", timeout=5000
        ),
        "3.2 the scope button shows as chosen",
    )
    see(
        results.locator(".mc-db-results-empty"),
        "No matches.",
        "3.2/3.5 Owned only leaves out unowned cards: No matches.",
    )
    page.get_by_role("button", name="All", exact=True).click()
    waits(
        lambda: expect(result("Tide Caller")).to_be_visible(timeout=5000),
        "3.2 switching scope searches again",
    )

    page.route("**/api/card_search*", lambda route: route.abort(), times=1)
    search.fill("Ste")
    see(
        results.locator(".mc-db-results-empty"),
        "Search failed.",
        "3.5 a failed search says Search failed.",
    )
    search.fill("Emb")
    waits(
        lambda: expect(result("Ember Bolt")).to_be_visible(timeout=5000),
        "3.5 the next search works",
    )

    # Adding: one copy more, no reload, no popup (checklist 3.4 owner decision, 2.10).
    page.get_by_role("button", name="Add Ember Bolt to the main deck").click()
    see(
        row("Ember Bolt").locator(".mc-db-row-qty"),
        "5",
        "3.4 + Main on a card in the deck adds one copy (4 -> 5)",
    )
    see(main_tab, "Main · 8", "3.4 the Main total follows")
    see(meta, "standard · 9 cards · $7.25", "3.4 the header line follows")
    r.check(
        world.query(
            "SELECT quantity FROM deck_cards WHERE deck_id=1 AND card_name='Ember Bolt' AND is_sideboard=0"
        )
        == [(5,)],
        "3.4 stored at once",
    )
    page.get_by_role("button", name="Add Ember Bolt to the sideboard").click()
    see(side_tab, "Sideboard · 2", "3.4 + Side starts a sideboard row")
    side_tab.click()
    see(row("Ember Bolt").locator(".mc-db-row-qty"), "1", "3.4 Ember Bolt has 1 in the sideboard")
    main_tab.click()
    r.check(page.evaluate("window.__mcNoReload === 1"), "2.10 adding never reloads the page")
    r.check(dialogs == [], f"adding never shows a browser popup ({dialogs})")
    see(status, "Saved", "1.5 still Saved")

    # --- Advanced search ------------------------------------------------------------------
    modal = page.locator("#deckAdvancedSearchModal")
    form = page.locator("#deckAdvancedForm")
    adv_status = modal.locator("[role=status]")
    page.get_by_role("button", name="Advanced search").click()
    waits(
        lambda: expect(modal).to_be_visible(timeout=5000),
        "3.7 the Advanced search button opens the modal",
    )
    form.locator("input[name=card_name]").fill("Tide")
    before = len(advanced_requests)
    form.locator("button[type=submit]").click()
    see(
        adv_status,
        re.compile(r"^1 result · via \S+"),
        "3.7 the count line: 1 result · via <engine>",
    )
    card = modal.locator(".mc-adv-card", has_text="Tide Caller")
    waits(lambda: expect(card).to_be_visible(timeout=5000), "3.7 the result card shows")
    see(card.locator(".mc-adv-card-type"), "Creature — Merfolk", "3.7 with its type line")
    r.check(
        len(advanced_requests) - before == 1,
        f"3.7 one request per search ({len(advanced_requests) - before})",
    )
    card.get_by_role("button", name="Add Tide Caller to the main deck").click()
    see(
        adv_status,
        "Added Tide Caller to the main deck.",
        "3.7 + Main from the modal says it was added",
    )
    form.locator("[data-search-reset]").click()
    waits(
        lambda: expect(modal.locator(".mc-adv-card")).to_have_count(0, timeout=5000),
        "3.7 Reset clears the results",
    )
    see(adv_status, "", "3.7 Reset clears the count line")
    form.locator("input[name=card_name]").fill("zzzz")
    form.locator("button[type=submit]").click()
    see(modal.locator(".mc-db-results-empty"), "No matches.", "3.7 no matches")
    modal.locator(".btn-close").click()
    waits(lambda: expect(modal).to_be_hidden(timeout=5000), "3.7 the modal closes")
    see(
        row("Tide Caller").locator(".mc-db-row-qty"),
        "3",
        "3.7 the deck behind the modal shows the added copy (2 -> 3)",
    )

    # Leaving and coming back: the results component is mounted once.
    page.click(".mc-breadcrumb a[href='/decks']")
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "leaving the builder")
    page.evaluate("window.spaNavigate('/deck/1/builder')")
    page.wait_for_selector("#deckBuilderRoot .mc-db-row")
    page.get_by_role("button", name="Advanced search").click()
    waits(
        lambda: expect(modal).to_be_visible(timeout=5000), "the modal opens after an SPA round trip"
    )
    form.locator("input[name=card_name]").fill("Steel")
    before = len(advanced_requests)
    form.locator("button[type=submit]").click()
    waits(
        lambda: expect(modal.locator(".mc-adv-card", has_text="Steel Guardian")).to_be_visible(
            timeout=5000
        ),
        "the advanced search works after an SPA round trip",
    )
    page.wait_for_timeout(300)
    r.check(
        len(advanced_requests) - before == 1,
        f"one request per search after the round trip ({len(advanced_requests) - before})",
    )
    r.check(modal.locator(".mc-adv-card").count() == 1, "the results show once")

    # Leaving with the modal open (history back) leaves no backdrop behind.
    page.go_back()
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "back with the modal open")
    waits(
        lambda: page.wait_for_selector(".modal-backdrop", state="detached", timeout=5000),
        "leaving with the modal open leaves no backdrop",
    )
    r.check(page.locator("body.modal-open").count() == 0, "the page scrolls again after leaving")

    # --- A new deck: adding, then the row buttons (carried from ticket 05) ------------------
    page.goto(f"{BASE}/deck/new/builder")
    page.wait_for_selector("#deckBuilderRoot .mc-db-title")
    search.fill("Ste")
    waits(
        lambda: expect(result("Steel Guardian")).to_be_visible(timeout=5000),
        "new deck: the search works",
    )
    page.get_by_role("button", name="Add Steel Guardian to the main deck").click()
    see(
        row("Steel Guardian").locator(".mc-db-row-qty"), "1", "new deck: + Main starts a row with 1"
    )
    page.get_by_role("button", name="Add Steel Guardian to the main deck").click()
    see(
        row("Steel Guardian").locator(".mc-db-row-qty"), "2", "new deck: + Main again adds one copy"
    )
    page.get_by_role("button", name="Add Steel Guardian to the sideboard").click()
    see(side_tab, "Sideboard · 1", "new deck: + Side")
    press("Steel Guardian", "One more ")
    see(row("Steel Guardian").locator(".mc-db-row-qty"), "3", "05 carried: + on a new deck")
    press("Steel Guardian", "One fewer ")
    see(row("Steel Guardian").locator(".mc-db-row-qty"), "2", "05 carried: − on a new deck")
    see(meta, "3 cards · $9.00", "new deck: the header line follows")
    press("Steel Guardian", "Move to sideboard: ")
    see(main_tab, "Main · 0", "05 carried: ⇄ empties the main deck")
    see(side_tab, "Sideboard · 2", "05 carried: ⇄ sets the sideboard row to the moved copies")
    search.fill("Emb")
    waits(
        lambda: expect(result("Ember Bolt")).to_be_visible(timeout=5000), "new deck: second search"
    )
    page.get_by_role("button", name="Add Ember Bolt to the main deck").click()
    see(main_tab, "Main · 1", "new deck: Ember Bolt added")
    side_tab.click()
    press("Steel Guardian", "Remove ")
    see(side_tab, "Sideboard · 0", "05 carried: × on a new deck")
    main_tab.click()
    r.check(
        world.query("SELECT COUNT(*) FROM decks") == [(1,)],
        "1.4 a new deck stores nothing before Save",
    )
    page.get_by_role("button", name="Save deck").click()
    see(status, "Saved", "05 carried: Save with cards")
    saved = world.query(
        "SELECT d.id, c.card_name, c.quantity, c.is_sideboard FROM decks d JOIN deck_cards c ON c.deck_id = d.id WHERE d.id != 1"
    )
    r.check(
        saved and [row_[1:] for row_ in saved] == [("Ember Bolt", 1, 0)],
        f"05 carried: the saved deck holds exactly its rows ({saved})",
    )
    r.check(dialogs == [], f"no browser popup anywhere ({dialogs})")

    r.check(not failed, f"no answer failed except the faked ones ({failed})")
    csp = [c for c in console if "Content Security Policy" in c or "Refused" in c]
    r.check(not csp, f"no CSP violations ({len(csp)})")
    errors = [
        c
        for c in console
        if c.startswith(("error", "pageerror")) and "Failed to load resource" not in c
    ]
    r.check(not errors, f"no console errors ({len(errors)})")
    for c in console:
        print("     console:", c)
    browser.close()
r.finish()
