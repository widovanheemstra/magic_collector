# 26: Strict Content-Security-Policy

**What to build:** With inline JS gone and assets vendored, enforce a strict CSP.

**Blocked by:** 24, 25

**Status:** ready-for-human

**Requirements:** S5, S10

## Acceptance criteria

- [ ] CSP enforced: `default-src 'self'; script-src 'self'; style-src 'self'` (plus only the hashes/nonces really needed); `img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:`; `connect-src 'self'`; `frame-ancestors 'none'`; `base-uri 'self'`; `form-action 'self'`
- [ ] No CSP violations in the browser console on any page (checked by hand, pages listed in comments)
- [ ] Test asserts the header value
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- 2026-12-29 (Claude Opus 5.5): code done, browser check not done. `web/headers.py` now enforces the policy from the acceptance criteria, plus `font-src 'self'; manifest-src 'self'; worker-src 'self'; object-src 'none'` (no report-only header any more). No hashes or nonces are needed. To get there, the 15 inline `style=""` attributes were replaced: `data-cols` with CSS rules, `hidden` for display:none (the JS now toggles `.hidden`), and `data-bg`, `data-pct-width` and `data-pct-height`, which `core.js` (`mcApplyInlineStyles`, also run after each SPA swap) applies through CSSOM. Tests fail on any `style=` or `<style>` in templates and on `setAttribute('style'` or `style="` in static JS. The test asserts the exact header value.
- **Behaviour change (decision for the owner):** with `img-src` limited to this site and Scryfall, a tile image URL from another host could not be shown, so `check_tile_image_url` now refuses it with a field error. Scryfall card images and paths on this site (uploads) are accepted. The local database has no tile URL on another host (checked on a copy). The alternative is adding `https:` to `img-src` and dropping the check.
- `/theme-demo` (debug only) sends its own looser policy (`THEME_DEMO_CSP`: Font Awesome and Google Fonts CDNs, inline styles).
- **Browser check: NOT done** (the sandbox blocks a local server and headless Chromium). By hand: open every page from the ticket 25 list with the console open, and confirm there are no CSP violations and that progress bars, deck curve bars, binder and deck covers, the update-prices status box and the tile preview all show.
