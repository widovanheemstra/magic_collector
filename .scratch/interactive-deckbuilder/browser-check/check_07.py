r"""Browser check of ticket 07: the right column, grouping and the deck actions.

Run outside a sandbox that blocks Chromium (it needs macOS Mach ports):

    uv run --with playwright python .scratch/interactive-deckbuilder/browser-check/check_07.py \
      [path/to/chromium]

Covers checklist 1.1 (colours, cover credit), 1.6, 2.2, 2.3, 2.7, 4.1-4.5 (with the owner
decision on 4.5), 5.3, 6.1-6.7 (decisions: Paste replaces the cards; Edit, Paste and Empty
update the page in place) on a saved deck and a new deck, plus the dialogs after an SPA
round trip. Not covered: a cover upload (web tests), the downloaded file in other browsers.
"""

import re
import sys
from pathlib import Path

from harness import BASE, Results, World
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

world = World()
world.scryfall_offline()  # a pasted unknown card is "not found", never fetched
world.own("c1", 3)  # Ember Bolt: 3 of 4
world.own("c2", 2)  # Tide Caller: 2 of 2
world.add_deck_row(1, "Nowhere Card", 1)  # not in the catalog
ART = "https://cards.scryfall.io/art_crop/front/0/a/c2.jpg"
world.execute(
    "UPDATE cards SET artist = 'Test Artist', "
    "image_uris = '{\"normal\": \"https://cards.scryfall.io/normal/front/e/b/c1.jpg\"}' WHERE id = 'c1'"
)
TIDE = "https://cards.scryfall.io/normal/front/0/a/0a1b2c3d-0000-4000-8000-0000000000c2.jpg"
world.execute(
    "UPDATE cards SET artist = 'Tide Painter', image_uris = ? WHERE id = 'c2'",
    '{"normal": "%s"}' % TIDE,
)
world.execute("UPDATE decks SET image_url = ?, image_card_id = 'c2' WHERE id = 1", ART)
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


def has(locator, text, msg):
    """The locator's text contains this text within 5 s."""
    waits(lambda: expect(locator).to_contain_text(text, timeout=5000), msg)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
    ctx = browser.new_context(service_workers="block", accept_downloads=True)
    ctx.route("**/*", world.handle)
    page = ctx.new_page()
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    expected_failures = []  # answers a step expects to fail
    failed = []
    page.on(
        "response",
        lambda resp: (
            failed.append(f"{resp.status} {resp.url}")
            if resp.status >= 400 and "mc.test" in resp.url
            else None
        ),
    )

    main_tab = page.get_by_role("tab", name="Main", exact=False)
    side_tab = page.get_by_role("tab", name="Sideboard", exact=False)
    meta = page.locator(".mc-db-meta")
    title = page.locator(".mc-db-title")
    overview = page.locator(".mc-db-preview")
    notice = page.locator("#deckBuilderRoot .mc-update-status")
    search = page.get_by_label("Search cards to add")

    def row(name):
        """The row of a card in the shown zone."""
        return page.locator("[role=tabpanel]:not([hidden]) .mc-db-row", has_text=name)

    def press(name, label):
        """Hover a deck row (its buttons show on hover) and press one of them."""
        row(name).hover()
        page.get_by_role("button", name=f"{label}{name}").click()

    def menu(item):
        """Open the deck menu (⋯) and choose an item."""
        page.get_by_role("button", name="Deck menu").click()
        page.locator(".mc-db-menu .dropdown-item", has_text=item).click()

    def dialog(dialog_id):
        """A builder dialog, once it is shown."""
        modal = page.locator(f"#{dialog_id}")
        waits(lambda: expect(modal).to_be_visible(timeout=5000), f"the {dialog_id} dialog opens")
        return modal

    def closed(modal, msg):
        """The dialog is closed and its backdrop gone."""
        waits(lambda: expect(modal).to_be_hidden(timeout=5000), msg)
        waits(
            lambda: page.wait_for_selector(".modal-backdrop", state="detached", timeout=5000),
            f"{msg}: no backdrop left",
        )

    def ready():
        """The builder has mounted."""
        page.wait_for_selector("#deckBuilderRoot .mc-db-title")

    # --- A saved deck: header, rows, right column ---------------------------------------
    page.goto(f"{BASE}/decks")
    page.evaluate("window.spaNavigate('/deck/1/builder?missing=Foo|Bar')")
    ready()
    page.evaluate("window.__mcSpaMarker = 1")
    see(notice, "2 cards couldn't be found: Foo, Bar", "1.6 a ?missing= banner names the cards")
    r.check(
        page.locator(".mc-db-title-row img.mc-mana-sm").evaluate_all("els => els.map(e => e.alt)")
        == ["W", "U", "R"],
        "1.1 the colour pips, in WUBRG order",
    )
    see(meta, "standard · 9 cards · $7.00", "1.1 the meta line")
    see(
        page.locator(".mc-db-head .mc-credit"),
        "Illustrated by Tide Painter · © Wizards of the Coast",
        "1.1 the cover credits its artist (C9)",
    )
    see(row("Ember Bolt").locator(".mc-db-row-own"), "Have 3", "2.2 Have N")
    see(row("Tide Caller").locator(".mc-db-row-own"), "Owned", "2.2 Owned")
    see(row("Hybrid Sprite").locator(".mc-db-row-own"), "Missing", "2.2 Missing")
    see(row("Nowhere Card").locator(".mc-db-row-own"), "Not found", "2.2 Not found")
    waits(
        lambda: expect(row("Nowhere Card")).to_have_class(
            re.compile(r"\bis-missing\b"), timeout=5000
        ),
        "2.2 an unknown card's row is marked",
    )
    see(
        overview.locator(".mc-db-own-num"),
        re.compile(r"^5 / 9\s+owned$"),
        "4.2 copies owned of all copies",
    )
    has(
        overview.locator(".mc-db-own-missing"),
        "Missing 3: Ember Bolt, Hybrid Sprite, Steel Guardian.",
        "4.5 fixed: Missing names the cards you own too few copies of",
    )
    has(
        overview.locator(".mc-db-own-missing"),
        "Not found 1: Nowhere Card.",
        "4.5 fixed: unknown cards apart",
    )
    see(
        overview.locator(".mc-db-checks li"),
        [
            "9 cards · 5 unique",
            "Colors: W · U · R",
            "3 cards short in your collection",
            "1 card not found",
        ],
        "4.3 the checks (4.5 fixed: no 'All cards owned')",
    )
    waits(
        lambda: expect(overview.locator(".mc-db-curve-col")).to_have_count(3, timeout=5000),
        "4.3 the mana curve has a bar per mana value (0, 1, 2)",
    )
    has(
        overview.locator(".mc-db-warnings"),
        "Standard decks need at least 60 cards (this deck has 8).",
        "4.4 the warnings",
    )
    overview.locator(".mc-db-preview-img").hover()
    waits(
        lambda: expect(page.locator(".mc-hover-pop")).to_be_visible(timeout=5000),
        "4.1 the preview shows the card popup on hover",
    )
    page.mouse.move(0, 0)

    # Owner request: the preview follows the hovered row, else the deck's main card.
    preview_img = overview.locator(".mc-db-preview-img")
    main_card = preview_img.get_attribute("src")
    row("Tide Caller").hover()
    waits(
        lambda: expect(preview_img).to_have_attribute("src", TIDE, timeout=5000),
        "preview: hovering a row shows its card",
    )
    r.check(preview_img.get_attribute("alt") == "Tide Caller", "preview: ... with its name")
    row("Nowhere Card").hover()
    waits(
        lambda: expect(preview_img).to_have_attribute("src", main_card, timeout=5000),
        "preview: a row without an image shows the main card",
    )
    page.mouse.move(0, 0)
    waits(
        lambda: expect(preview_img).to_have_attribute("src", main_card, timeout=5000),
        "preview: leaving the rows shows the main card again",
    )

    # Show missing only (4.2), grouping (2.3).
    overview.get_by_role("button", name="Show missing only").click()
    waits(
        lambda: expect(row("Tide Caller")).to_have_count(0, timeout=5000),
        "4.2 Show missing only hides owned rows",
    )
    r.check(row("Ember Bolt").count() == 1, "4.2 ... and keeps the rows you own too few of")
    overview.get_by_role("button", name="Show all").click()
    waits(lambda: expect(row("Tide Caller")).to_have_count(1, timeout=5000), "4.2 Show all")
    has(
        page.locator("[role=tabpanel]:not([hidden]) .mc-db-group-head").first,
        "Creatures",
        "2.3 grouped by type",
    )
    page.get_by_role("button", name="Group cards by").click()
    page.locator(".mc-db-groupby .dropdown-item", has_text="Mana value").click()
    see(
        page.locator("[role=tabpanel]:not([hidden]) .mc-db-group-head span:first-child"),
        ["Mana value 1", "Mana value 2", "Unknown"],
        "2.3 grouped by mana value",
    )
    r.check("group=cmc" in page.url, "2.3 the URL keeps the mode")
    page.reload()
    ready()
    has(
        page.get_by_role("button", name="Group cards by"),
        "Mana value",
        "2.3 a reload keeps the mode",
    )
    page.evaluate("window.__mcSpaMarker = 1")

    # A change refreshes the warnings and the right column (2.7).
    press("Ember Bolt", "One more ")
    has(
        overview.locator(".mc-db-warnings"), "(this deck has 9)", "2.7 the warnings follow a change"
    )
    see(
        overview.locator(".mc-db-own-num"),
        re.compile(r"^5 / 10\s+owned$"),
        "2.7 ownership follows a change",
    )

    # Export list (5.3).
    with page.expect_download() as info:
        page.get_by_role("button", name="Export list").click()
    download = info.value
    text = Path(download.path()).read_text(encoding="utf-8")
    r.check(
        download.suggested_filename == "Test-Burn.txt",
        f"5.3 the file name ({download.suggested_filename})",
    )
    r.check(
        text.startswith("// Test Burn\n\n// Main deck\n5 Ember Bolt\n"),
        "5.3 the list, in the shown order",
    )
    r.check(text.endswith("\n\n// Sideboard\n1 Steel Guardian"), "5.3 ... with the sideboard")

    # Edit deck (6.1, 6.2): filled in, previews a format, saves in place.
    menu("Edit deck")
    edit = dialog("editDeckModal")
    r.check(
        edit.get_by_label("Name", exact=True).input_value() == "Test Burn",
        "6.1 the dialog starts from the deck",
    )
    r.check(edit.get_by_label("Cover image URL").input_value() == ART, "6.1 ... and its cover")
    edit.get_by_label("Format", exact=True).select_option("")
    edit.get_by_label("Format", exact=True).select_option("standard")
    has(
        edit.locator(".mc-db-warnings"),
        "need at least 60 cards",
        "6.2 a format previews its warnings",
    )
    edit.get_by_label("Name", exact=True).fill("Hot Burn")
    edit.get_by_label("Description").fill("Fast")
    edit.get_by_label("Format", exact=True).select_option("")
    edit.get_by_role("button", name="Save", exact=True).click()
    closed(edit, "6.1 Save closes the dialog")
    see(title, "Hot Burn", "6.1 the title follows")
    see(meta, "10 cards · $7.25", "6.1 the meta line follows (no format)")
    waits(
        lambda: expect(overview.locator(".mc-db-warnings")).to_have_count(0, timeout=5000),
        "4.4 the warnings block hides when empty",
    )
    r.check(
        world.query("SELECT name, description, format, image_url FROM decks WHERE id = 1")
        == [("Hot Burn", "Fast", "", ART)],
        "6.1 stored, cover kept",
    )
    r.check(page.evaluate("window.__mcSpaMarker === 1"), "6.1 updated in place, no reload")
    r.check(page.title() == "Hot Burn - Magic Collector", "6.1 the tab title follows")

    # Paste list (6.4 fixed; it replaces the cards).
    menu("Paste list")
    paste = dialog("pasteListModal")
    paste.get_by_label("Main deck").fill("// Main deck\n2 Tide Caller (TST) 2\n1 Nowhere Card")
    paste.get_by_label("Sideboard").fill("1 Ember Bolt")
    paste.get_by_role("button", name="Save list").click()
    closed(paste, "6.4 Save list closes the dialog")
    see(notice, "1 card couldn't be found: Nowhere Card", "6.4 unknown names are reported")
    see(main_tab, "Main · 2", "6.4 the list replaced the main deck")
    see(side_tab, "Sideboard · 1", "6.4 ... and the sideboard")
    r.check(
        sorted(
            world.query(
                "SELECT card_name, quantity, is_sideboard FROM deck_cards WHERE deck_id = 1"
            )
        )
        == [("Ember Bolt", 1, 1), ("Tide Caller", 2, 0)],
        "6.4 stored",
    )
    r.check(
        world.query("SELECT name, description FROM decks WHERE id = 1") == [("Hot Burn", "Fast")],
        "6.4 the header is kept",
    )
    r.check(page.evaluate("window.__mcSpaMarker === 1"), "6.4 updated in place, no reload")

    # Empty deck (6.6) and Add to collection (6.5).
    menu("Empty deck")
    empty = dialog("emptyDeckModal")
    has(empty, "Empty “Hot Burn”?", "6.6 the confirmation names the deck")
    empty.get_by_role("button", name="Empty deck").click()
    closed(empty, "6.6 confirming closes the dialog")
    see(main_tab, "Main · 0", "6.6 the deck is empty")
    r.check(
        world.query("SELECT COUNT(*) FROM deck_cards WHERE deck_id = 1") == [(0,)], "6.6 stored"
    )
    r.check(
        "/deck/1/builder" in page.url and page.evaluate("window.__mcSpaMarker === 1"),
        "6.6 the page stays, updated in place",
    )
    expected_failures.append("/deck/1/add_to_collection")
    menu("Add deck to collection")
    see(notice, "This deck has no cards to add", "6.5 an empty deck is refused inline")
    search.fill("Tide")
    page.get_by_role("button", name="Add Tide Caller to the main deck").click()
    see(main_tab, "Main · 1", "Tide Caller added")
    menu("Add deck to collection")
    waits(
        lambda: page.wait_for_url(re.compile(r"/collection/\d+$"), timeout=5000),
        "6.5 Add deck to collection opens the deck's binder",
    )
    has(page.locator("#spaContent"), "Deck: Hot Burn", "6.5 ... the 'Deck: <name>' binder")

    # Dialogs after an SPA round trip; leaving with one open.
    page.evaluate("window.spaNavigate('/deck/1/builder')")
    ready()
    menu("Edit deck")
    edit = dialog("editDeckModal")
    r.check(page.locator("#editDeckModal").count() == 1, "one Edit dialog after a round trip")
    r.check(
        edit.get_by_label("Name", exact=True).input_value() == "Hot Burn",
        "the dialog shows the deck after a round trip",
    )
    page.go_back()
    waits(
        lambda: page.wait_for_url(re.compile(r"/collection/\d+$"), timeout=5000),
        "back with the dialog open",
    )
    waits(
        lambda: page.wait_for_selector(".modal-backdrop", state="detached", timeout=5000),
        "leaving with a dialog open leaves no backdrop",
    )
    r.check(page.locator("body.modal-open").count() == 0, "the page scrolls again after leaving")

    # Delete deck (6.7).
    page.evaluate("window.spaNavigate('/deck/1/builder')")
    ready()
    menu("Delete deck")
    delete = dialog("deleteDeckModal")
    delete.get_by_role("button", name="Delete", exact=True).click()
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "6.7 Delete goes to /decks")
    r.check(
        world.query("SELECT COUNT(*) FROM decks WHERE id = 1") == [(0,)], "6.7 the deck is deleted"
    )

    # --- A new deck ---------------------------------------------------------------------
    page.goto(f"{BASE}/deck/new/builder")
    ready()
    search.fill("Emb")
    page.get_by_role("button", name="Add Ember Bolt to the main deck").click()
    see(
        row("Ember Bolt").locator(".mc-db-row-own"),
        "Owned",
        "new deck: rows say whether you own them",
    )
    has(
        page.locator("[role=tabpanel]:not([hidden]) .mc-db-group-head").first,
        "Instants",
        "new deck: grouped",
    )
    see(overview.locator(".mc-db-checks li").last, "All cards owned", "new deck: the checks")
    with page.expect_download() as info:
        page.get_by_role("button", name="Export list").click()
    r.check(info.value.suggested_filename == "Untitled-deck.txt", "new deck: export")
    menu("Edit deck")
    edit = dialog("editDeckModal")
    r.check(edit.get_by_label("Or upload an image").count() == 0, "new deck: no upload before Save")
    edit.get_by_label("Format", exact=True).select_option("standard")
    has(
        edit.locator(".mc-db-warnings"),
        "this deck has 1",
        "new deck: a format previews its warnings",
    )
    edit.get_by_label("Name", exact=True).fill("Draft X")
    edit.get_by_label("Description").fill("Try out")
    edit.get_by_role("button", name="Save", exact=True).click()
    closed(edit, "new deck: Save closes the dialog")
    see(title, "Draft X", "new deck: the title follows")
    see(meta, "standard · 1 cards · $0.25", "new deck: the meta line follows")
    has(overview.locator(".mc-db-warnings"), "this deck has 1", "new deck: the warnings show")
    menu("Paste list")
    paste = dialog("pasteListModal")
    paste.get_by_label("Main deck").fill("3 Tide Caller")
    paste.get_by_role("button", name="Save list").click()
    closed(paste, "new deck: Save list closes the dialog")
    see(main_tab, "Main · 3", "new deck: the list replaced the cards (3 Tide Caller, 2 owned)")
    r.check(row("Ember Bolt").count() == 0, "new deck: ... Ember Bolt is gone")
    # The filter lets go once nothing is missing (review fix: it could hide every row).
    overview.get_by_role("button", name="Show missing only").click()
    press("Tide Caller", "One fewer ")  # 3 -> 2, and 2 are owned
    see(main_tab, "Main · 2", "new deck: one fewer")
    waits(
        lambda: expect(row("Tide Caller")).to_have_count(1, timeout=5000),
        "4.2 with nothing missing, the filter shows every row again",
    )
    r.check(
        overview.get_by_role("button", name=re.compile("Show")).count() == 0,
        "4.2 ... and its button is gone",
    )
    menu("Add deck to collection")
    see(notice, "Save the deck first to add it to your collection.", "6.5 new deck: save first")
    menu("Empty deck")
    empty = dialog("emptyDeckModal")
    empty.get_by_role("button", name="Empty deck").click()
    closed(empty, "new deck: Empty closes the dialog")
    see(main_tab, "Main · 0", "6.6 new deck: emptied")
    menu("Paste list")
    paste = dialog("pasteListModal")
    paste.get_by_label("Main deck").fill("2 Ember Bolt")
    paste.get_by_role("button", name="Save list").click()
    closed(paste, "new deck: the second paste")
    r.check(world.query("SELECT COUNT(*) FROM decks") == [(0,)], "1.4 nothing stored before Save")
    page.get_by_role("button", name="Save deck").click()
    waits(
        lambda: page.wait_for_url(re.compile(r"/deck/\d+/builder"), timeout=5000),
        "5.2 Save stores the deck",
    )
    saved = world.query("SELECT id, name, description, format FROM decks")
    r.check(
        [s[1:] for s in saved] == [("Draft X", "Try out", "standard")],
        f"5.2 with its header ({saved})",
    )
    r.check(
        world.query("SELECT card_name, quantity FROM deck_cards") == [("Ember Bolt", 2)],
        "5.2 and its cards",
    )

    page.goto(f"{BASE}/deck/new/builder")
    ready()
    menu("Delete deck")
    delete = dialog("deleteDeckModal")
    has(delete, "Nothing was saved yet", "6.7 new deck: the confirmation")
    delete.get_by_role("button", name="Delete", exact=True).click()
    waits(lambda: page.wait_for_url("**/decks", timeout=5000), "6.7 new deck: straight to /decks")
    r.check(
        page.locator(".mc-leave-modal").count() == 0
        or not page.locator(".mc-leave-modal").is_visible(),
        "6.7 new deck: no leave-page question",
    )
    r.check(world.query("SELECT COUNT(*) FROM decks") == [(1,)], "6.7 new deck: nothing stored")

    r.check(dialogs == [], f"no browser popup anywhere ({dialogs})")
    unexpected = [f for f in failed if not any(e in f for e in expected_failures)]
    r.check(not unexpected, f"no answer failed except the expected ones ({unexpected})")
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
