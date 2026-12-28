# 26: Strict Content-Security-Policy

**What to build:** With inline JS gone and assets vendored, enforce a strict CSP.

**Blocked by:** 24, 25

**Status:** ready-for-agent

**Requirements:** S5, S10

## Acceptance criteria

- [ ] CSP enforced: `default-src 'self'; script-src 'self'; style-src 'self'` (plus only the hashes/nonces really needed); `img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:`; `connect-src 'self'`; `frame-ancestors 'none'`; `base-uri 'self'`; `form-action 'self'`
- [ ] No CSP violations in the browser console on any page (checked by hand, pages listed in comments)
- [ ] Test asserts the header value
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

