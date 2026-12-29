# 28: User accounts, login and local single-user mode

**What to build:** Add users and login. Local use keeps working without a login through an explicit single-user mode.

**Blocked by:** 19, 20, 21, 22

**Status:** done

**Requirements:** D3, D9; S11

## Acceptance criteria

- [x] `User` model + Alembic revision: id, username (unique), email (optional), password hash, is_admin, created_at, last_login_at
- [x] Flask-Login; passwords hashed with argon2 (`argon2-cffi`); login, logout and change-password pages; generic error messages (no user enumeration); login rate-limited
- [x] `magic-collector create-user [--admin]` CLI; self sign-up behind setting `allow_signup` (default false)
- [x] `AUTH_MODE=local-single-user` skips login and uses one built-in local user; startup refuses this mode when `host` is not loopback
- [x] Card, set and search pages are public; every other route requires login (a test lists all routes and checks each is either explicitly public or login-protected) (C11)
- [x] Test client fixture logs in by default; tests for login, logout, wrong password, rate limit, single-user mode
- [x] `docs/user/accounts.md` written
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

Done (agent). users table + migration 0004, Flask-Login with argon2id (services/accounts.py), login/logout(POST)/change-password/sign-up (ALLOW_SIGNUP, default off), generic login errors with a dummy hash check, @limits.login (RATE_LIMIT_LOGIN). Guard in web/auth.py: every endpoint private unless in PUBLIC_ENDPOINTS; anonymous HTML -> /login?next=, JSON -> 401, / -> /sets. AUTH_MODE=local-single-user (refused off loopback) via a request loader. CLI create-user [--admin] and set-password (--password-stdin). conftest: test user in fresh_db, client signed in, anon_client. tests/web/test_accounts.py checks every route. Decisions for the owner: default AUTH_MODE is accounts (.env.example uses local-single-user); currency/theme switches need a login until ticket 29 adds a cookie-only path for anonymous visitors; the mobile tab bar has no logout (sidebar only).
