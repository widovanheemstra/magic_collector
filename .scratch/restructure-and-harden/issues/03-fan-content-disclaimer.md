# 03: Fan Content disclaimer, Scryfall credit and branding check

**What to build:** Add the Wizards Fan Content Policy disclaimer and a Scryfall/price notice to the footer of every page and to the README, and check that the app's own branding does not use Wizards or Scryfall logos or symbols.

**Blocked by:** None

**Status:** ready-for-agent

**Requirements:** C7, C12; terms T6, T8

## Acceptance criteria

- [ ] `base.html` footer shows, word for word: "Magic Collector is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC."
- [ ] The footer also shows: "Card data and images provided by Scryfall. Prices are estimates; no guarantee." with a link to https://scryfall.com and to the Fan Content Policy (https://company.wizards.com/en/legal/fancontentpolicy)
- [ ] The footer is visible on every page, also on small screens, and does not cover content
- [ ] README has the same disclaimer in a "Legal" section
- [ ] Favicons, `apple-touch-icon`, `android-chrome-*` icons and `site.webmanifest` are checked: no Wizards logo, Planeswalker symbol, set symbol or Scryfall logo used as app branding. Any that do are replaced with a neutral icon (record the result in the ticket comments)
- [ ] The app name is plain text everywhere (no Magic: The Gathering logo font/styling)
- [ ] Web test: every page template (render each route in the test suite's sample world) contains the exact disclaimer text
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

