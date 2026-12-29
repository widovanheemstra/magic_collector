# 27: Mobile layout and installable PWA

**What to build:** Make the site work like an app on phones (decision D12).

**Blocked by:** 25

**Status:** done

**Requirements:** D12

## Acceptance criteria

- [x] All pages usable at 360 px width: tables, deck builder and selection mode adapt; touch targets ≥ 44 px; hover card preview has a tap alternative
- [x] `site.webmanifest` complete: `name`, `short_name`, `start_url`, `scope`, `display: standalone`, theme/background colours for light and dark, icons 192/512 + maskable
- [x] Service worker caches only the app shell and static assets; never caches HTML with personal data, API responses or POSTs; offline page shown when offline
- [x] Installable in Chrome/Android and iOS Safari on localhost (checked by hand, recorded in comments)
- [x] Footer disclaimer (C7) still visible on mobile
- [x] `docs/user/features.md` describes installing the app on a phone
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

Agent part done; needs a check by hand in a browser (the sandbox blocks local port binding and headless Chromium, so nothing was run in a browser). Built: complete site.webmanifest (id/start_url/scope '/', standalone, theme/background #f2f2f3, icons 192, 512 and a new maskable 512 under /static/; the old manifest pointed at /android-chrome-*.png, which did not exist); light and dark theme-color, viewport-fit=cover and Apple meta tags in base.html; service worker static/js/sw.js served at /sw.js (no-cache, version in the cache name), caching only /static/ and /offline, pages network-only with the offline page as fallback, no API/uploads/non-GET; offline.html standalone (no personal data, disclaimer kept); phone CSS after the data-cols rules (4/3/2 card columns at 1023/767/479 px, tables scroll sideways, 44 px controls and no hover popup on coarse pointers, safe-area padding); features.md and frontend.md sections; tests/web/test_pwa.py. To check by hand and record here: (1) every page at 360 px in devtools (sets, cards, card detail, collection, binder, deck builder, search, selection mode, settings, login); (2) install in Chrome/Android and iOS Safari on localhost; (3) offline: stop the server, reload, see the offline page; (4) the footer disclaimer stays visible above the tab bar. Hover preview tap alternative: tapping a card opens its card page.

Browser check by the owner (2026-12-29): fail on two points, both fixed. (1) A strip of scrolling content showed between the footer and the tab bar: the footer sat 66px up but the tab bar is 61px high. Both now use --mc-tabbar-h (61px plus the safe-area inset); the footer has 14px bottom padding so the raised add button does not cover its text. (2) Card detail metadata (set, released, rarity, number, mana value, artist) was a cramped 3-column grid: below 768px it is now a list, one label/value row per field. Tests in test_pwa.py guard both. Re-check: footer tight on the tab bar on every page (also installed, with the home indicator), and the card detail list at 360px.

Re-check by the owner (2026-12-29): pass. Footer sits tight on the tab bar and the card detail metadata stacks as a list on phones.
