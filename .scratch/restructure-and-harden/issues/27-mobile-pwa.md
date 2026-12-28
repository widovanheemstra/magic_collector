# 27: Mobile layout and installable PWA

**What to build:** Make the site work like an app on phones (decision D12).

**Blocked by:** 25

**Status:** ready-for-agent

**Requirements:** D12

## Acceptance criteria

- [ ] All pages usable at 360 px width: tables, deck builder and selection mode adapt; touch targets ≥ 44 px; hover card preview has a tap alternative
- [ ] `site.webmanifest` complete: `name`, `short_name`, `start_url`, `scope`, `display: standalone`, theme/background colours for light and dark, icons 192/512 + maskable
- [ ] Service worker caches only the app shell and static assets; never caches HTML with personal data, API responses or POSTs; offline page shown when offline
- [ ] Installable in Chrome/Android and iOS Safari on localhost (checked by hand, recorded in comments)
- [ ] Footer disclaimer (C7) still visible on mobile
- [ ] `docs/user/features.md` describes installing the app on a phone
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

