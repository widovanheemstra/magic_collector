# 22: CSRF protection and no state changes over GET

**What to build:** Protect every state-changing request with a CSRF token and move the GET routes that change state to POST.

**Blocked by:** 11

**Status:** done

**Requirements:** S1, S2, S5

## Acceptance criteria

- [x] Flask-WTF `CSRFProtect` enabled app-wide; `SECRET_KEY`: in local mode, if not set, one is generated once and stored in `instance/secret_key` (git-ignored, file mode 600); outside local mode startup fails without it
- [x] All forms include the token; all JS `fetch`/XHR POSTs send it in an `X-CSRFToken` header (one shared helper in `static/js/`)
- [x] `/set_currency/<c>`, `/set_theme/<t>` and `/refresh_card/<id>` become POST; links become small forms/buttons; old GET URLs return 405
- [x] Tests: POST without token → 400; with token → works; the test client fixture sends tokens by default; GET on the changed routes → 405
- [x] `docs/dev/security.md` written (CSRF, no GET mutations, escaping in JS, error handling rules)
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- 2026-12-29 (Claude Opus 5.5): done. `web/security.py` enables `CSRFProtect`, resolves the secret key (generated once into `<INSTANCE_DIR>/secret_key`, mode 600, when `HOST` is loopback; startup fails on any other host without `SECRET_KEY`; ticket 28 adds `AUTH_MODE`, until then "local" means a loopback host). `static/js/csrf.js` wraps `fetch` once and adds `X-CSRFToken` to same-origin writes (Node tests in `tests/js/csrf.test.mjs`). POST-only now: `/set_currency/<c>`, `/set_theme/<t>`, `/refresh_card/<id>` and also `/collection/<id>/make_deck`, which created a deck over GET. The settings redirects now use `safe_referrer` (the raw Referer was an open redirect). Tests: `tests/web/test_csrf.py`; the `client` fixture sends tokens, `raw_client` does not.
- Not checked in a browser in this session (the sandbox has no browser). To check by hand: switch currency in the sidebar and on Settings, switch theme, make a deck from a binder, save a deck, create a binder with an upload.
