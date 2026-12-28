# 24: Error handling, security headers, cookies, pinned assets, rate limits and production server

**What to build:** Central error handling and the remaining hardening that does not need the JS extraction.

**Blocked by:** 11

**Status:** ready-for-agent

**Requirements:** S4, S5, S6, S7, S12, S13

## Acceptance criteria

- [ ] `web/errors.py`: handlers for 400/404/405/413/422/429/500 with HTML and JSON variants; no exception text or stack trace in any response; all 15 `str(e)` responses and bare `except Exception` blocks replaced or justified
- [ ] Security headers on every response: `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'` (CSP report-only for scripts until ticket 26), `Permissions-Policy`
- [ ] Session cookie flags: `HttpOnly`, `SameSite=Lax`, `Secure` when not local
- [ ] CDN assets pinned to exact versions with SRI `integrity` + `crossorigin`, or vendored into `static/vendor/` (preferred: vendored, so CSP can be `'self'`); `lucide@0` replaced by a fixed version
- [ ] Flask-Limiter on Scryfall-backed routes (`/fetch_*`, `/refresh_card`, `/update_collection_prices`, `/add_set_to_collection`) and public JSON endpoints (C13); in-memory storage locally
- [ ] `waitress` added; `magic-collector serve` runs it; `debug` stays off by default
- [ ] Tests: error responses contain no traceback; headers present; limiter returns 429 after the limit
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

