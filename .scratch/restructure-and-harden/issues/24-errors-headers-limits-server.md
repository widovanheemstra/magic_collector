# 24: Error handling, security headers, cookies, pinned assets, rate limits and production server

**What to build:** Central error handling and the remaining hardening that does not need the JS extraction.

**Blocked by:** 11

**Status:** done

**Requirements:** S4, S5, S6, S7, S12, S13

## Acceptance criteria

- [x] `web/errors.py`: handlers for 400/404/405/413/422/429/500 with HTML and JSON variants; no exception text or stack trace in any response; all 15 `str(e)` responses and bare `except Exception` blocks replaced or justified
- [x] Security headers on every response: `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'` (CSP report-only for scripts until ticket 26), `Permissions-Policy`
- [x] Session cookie flags: `HttpOnly`, `SameSite=Lax`, `Secure` when not local
- [x] CDN assets pinned to exact versions with SRI `integrity` + `crossorigin`, or vendored into `static/vendor/` (preferred: vendored, so CSP can be `'self'`); `lucide@0` replaced by a fixed version
- [x] Flask-Limiter on Scryfall-backed routes (`/fetch_*`, `/refresh_card`, `/update_collection_prices`, `/add_set_to_collection`) and public JSON endpoints (C13); in-memory storage locally
- [x] `waitress` added; `magic-collector serve` runs it; `debug` stays off by default
- [x] Tests: error responses contain no traceback; headers present; limiter returns 429 after the limit
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- 2026-12-29 (Claude Opus 5.5): done. `web/errors.py` answers 400/404/405/413/422/429/500 (and 502 for Scryfall) as JSON for scripts and `error.html` for browsers. The fallback is plain HTML when the page itself fails. Remaining `str(exc)` answers are gone (refresh_card, database stats, the price-refresh 'Unexpected error'). Bare `except Exception` is kept, with a justification comment, only at the NDJSON stream, the bulk loader's per-card retry and the error page fallback; `sync_missing_cards` now catches `ScryfallError` only. A Scryfall 429 is HTTP 429 now (it was 200 with `success: false`); the four tests that pinned 200 now expect 429, and the page scripts read the JSON either way. `web/headers.py`: nosniff, Referrer-Policy, Permissions-Policy, X-Frame-Options, enforced `frame-ancestors/base-uri/form-action/object-src`, and the strict policy as Report-Only. The session and currency cookies are HttpOnly + Lax (+ Secure off loopback). Vendored: Bootstrap 5.1.3 (matches the official SRI), lucide 0.577.0 (was `lucide@0`), Barlow fonts (was a Google Fonts @import). Font Awesome was used only by the debug `/theme-demo`, which now loads it pinned with SRI. `web/limits.py`: Flask-Limiter on the Scryfall routes (`RATE_LIMIT_SCRYFALL`) and the public JSON endpoints (`RATE_LIMIT_API`), memory storage. `magic-collector serve` runs waitress. Tests: `tests/web/test_errors_and_headers.py`.
- Note for ticket 26: `kaldheim-*.css` (theme demo only) still @imports Google Fonts.
