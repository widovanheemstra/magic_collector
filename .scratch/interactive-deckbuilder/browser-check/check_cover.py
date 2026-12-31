r"""Browser check of the ★ row button: a card of the deck as its cover (checklist 6.8).

Run outside a sandbox that blocks Chromium (it needs macOS Mach ports):

    uv run --with playwright python .scratch/interactive-deckbuilder/browser-check/check_cover.py \
      [path/to/chromium]

On a saved deck: ★ makes the card's art crop the cover with its artist credit, stored at
once, with no reload; the cover's ★ is pressed; a card without an image is refused
inline; a card not in the catalog has no ★; the cover's card is the preview whenever no row
is hovered. On a new deck there is no ★ at all.
"""

import sys

from harness import BASE, Results, World
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

ART = "https://cards.scryfall.io/art_crop/front/0/a/0a1b2c3d-0000-4000-8000-0000000000c1.jpg"
NORMAL = "https://cards.scryfall.io/normal/front/0/a/0a1b2c3d-0000-4000-8000-0000000000c1.jpg"
world = World()
world.add_deck_row(1, "Nowhere Card", 1)  # not in the catalog
world.execute(
    "UPDATE cards SET artist = 'Ember Artist', image_uris = ? WHERE id = 'c1'",
    '{"art_crop": "%s", "normal": "%s"}' % (ART, NORMAL),  # noqa: UP031
)
SPRITE_ART = "https://cards.scryfall.io/art_crop/front/0/a/0a1b2c3d-0000-4000-8000-0000000000c4.jpg"
SPRITE = "https://cards.scryfall.io/normal/front/0/a/0a1b2c3d-0000-4000-8000-0000000000c4.jpg"
world.execute(  # Hybrid Sprite: 1 copy, so it is never the most-copies preview
    "UPDATE cards SET image_uris = ? WHERE id = 'c4'",
    '{"art_crop": "%s", "normal": "%s"}' % (SPRITE_ART, SPRITE),  # noqa: UP031
)
r = Results()
console = []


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
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

    def row(name):
        """The row of a card in the shown zone."""
        return page.locator("[role=tabpanel]:not([hidden]) .mc-db-row", has_text=name)

    def star(name):
        """The ★ of a card's row (its buttons show on hover)."""
        row(name).hover()
        return page.get_by_role("button", name=f"Use {name} as deck cover")

    page.goto(f"{BASE}/deck/1")
    page.wait_for_selector("#deckBuilderRoot .mc-db-row")
    page.evaluate("window.__mcNoReload = 1")
    r.check(page.locator(".mc-head-cover").count() == 0, "no cover to start with")

    star("Ember Bolt").click()
    cover = page.locator(".mc-head-cover")
    waits(lambda: expect(cover).to_have_attribute("src", ART, timeout=5000), "★ sets the art crop")
    waits(
        lambda: expect(page.locator(".mc-db-head .mc-credit")).to_contain_text(
            "Illustrated by Ember Artist", timeout=5000
        ),
        "the cover credits its artist (C9)",
    )
    r.check(
        world.query("SELECT image_url, image_card_id FROM decks WHERE id = 1") == [(ART, "c1")],
        "stored at once, with its card",
    )
    pressed = star("Ember Bolt")
    waits(
        lambda: expect(pressed).to_have_attribute("aria-pressed", "true", timeout=5000),
        "the cover's ★ is pressed",
    )
    r.check(pressed.is_disabled(), "the cover's ★ cannot be pressed again")
    r.check(page.evaluate("window.__mcNoReload === 1"), "no reload")

    star("Tide Caller").click()
    waits(
        lambda: expect(page.locator(".mc-update-status.is-error")).to_have_text(
            "Tide Caller has no card image to use as the cover", timeout=5000
        ),
        "a card without an image is refused inline",
    )
    r.check(
        cover.get_attribute("src") == ART
        and world.query("SELECT image_url FROM decks WHERE id = 1") == [(ART,)],
        "the refused ★ keeps the cover",
    )
    row("Nowhere Card").hover()
    r.check(
        page.get_by_role("button", name="Use Nowhere Card as deck cover").count() == 0,
        "a card not in the catalog has no ★",
    )

    # The cover's card is the preview whenever no row is hovered (owner request).
    preview = page.locator(".mc-db-preview .mc-db-preview-img")
    away = page.locator(".mc-db-title-row")
    away.hover()
    waits(
        lambda: expect(preview).to_have_attribute("src", NORMAL, timeout=5000),
        "preview: Ember Bolt (cover and most copies)",
    )
    star("Hybrid Sprite").click()
    waits(
        lambda: expect(cover).to_have_attribute("src", SPRITE_ART, timeout=5000),
        "★ on a card with fewer copies sets the cover",
    )
    away.hover()
    waits(
        lambda: expect(preview).to_have_attribute("src", SPRITE, timeout=5000),
        "preview: the cover's card, not the card with most copies",
    )
    row("Ember Bolt").hover()
    waits(
        lambda: expect(preview).to_have_attribute("src", NORMAL, timeout=5000),
        "preview: a hovered row still shows its card",
    )
    away.hover()
    waits(
        lambda: expect(preview).to_have_attribute("src", SPRITE, timeout=5000),
        "preview: leaving the rows shows the cover's card again",
    )
    page.reload()
    page.wait_for_selector("#deckBuilderRoot .mc-db-row")
    waits(
        lambda: expect(preview).to_have_attribute("src", SPRITE, timeout=5000),
        "preview: the cover's card after a reload",
    )

    page.goto(f"{BASE}/decks")
    tile = page.locator(".mc-deck-card[href='/deck/1'] .mc-deck-cover")
    waits(
        lambda: expect(tile).to_have_attribute("data-bg", SPRITE_ART, timeout=5000),
        "the deck list's tile shows the new cover",
    )

    page.goto(f"{BASE}/deck/new")
    page.wait_for_selector("#deckBuilderRoot .mc-db-title")
    page.get_by_label("Search cards to add").fill("Emb")
    add = page.get_by_role("button", name="Add Ember Bolt to the main deck")
    waits(lambda: expect(add).to_be_visible(timeout=5000), "new deck: the search works")
    add.click()
    waits(lambda: expect(row("Ember Bolt")).to_be_visible(timeout=5000), "new deck: a row")
    row("Ember Bolt").hover()
    r.check(
        page.get_by_role("button", name="Use Ember Bolt as deck cover").count() == 0,
        "a new deck has no ★ (no cover before Save)",
    )

    r.check(not dialogs, f"no browser popup ({dialogs})")
    csp = [c for c in console if "Content Security Policy" in c or "Refused" in c]
    r.check(not csp, f"no CSP violations ({csp})")
    # "Failed to load resource": the refused ★ (400) and the card images the harness aborts.
    errors = [
        c
        for c in console
        if c.startswith(("error", "pageerror")) and "Failed to load resource" not in c
    ]
    r.check(not errors, f"no console errors ({errors})")
    browser.close()

r.finish()
