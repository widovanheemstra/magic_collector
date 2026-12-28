# 22: CSRF protection and no state changes over GET

**What to build:** Protect every state-changing request with a CSRF token and move the GET routes that change state to POST.

**Blocked by:** 11

**Status:** ready-for-agent

**Requirements:** S1, S2, S5

## Acceptance criteria

- [ ] Flask-WTF `CSRFProtect` enabled app-wide; `SECRET_KEY`: in local mode, if not set, one is generated once and stored in `instance/secret_key` (git-ignored, file mode 600); outside local mode startup fails without it
- [ ] All forms include the token; all JS `fetch`/XHR POSTs send it in an `X-CSRFToken` header (one shared helper in `static/js/`)
- [ ] `/set_currency/<c>`, `/set_theme/<t>` and `/refresh_card/<id>` become POST; links become small forms/buttons; old GET URLs return 405
- [ ] Tests: POST without token → 400; with token → works; the test client fixture sends tokens by default; GET on the changed routes → 405
- [ ] `docs/dev/security.md` written (CSRF, no GET mutations, escaping in JS, error handling rules)
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

