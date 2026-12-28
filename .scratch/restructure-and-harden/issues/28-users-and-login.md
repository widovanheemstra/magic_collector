# 28: User accounts, login and local single-user mode

**What to build:** Add users and login. Local use keeps working without a login through an explicit single-user mode.

**Blocked by:** 19, 20, 21, 22

**Status:** ready-for-agent

**Requirements:** D3, D9; S11

## Acceptance criteria

- [ ] `User` model + Alembic revision: id, username (unique), email (optional), password hash, is_admin, created_at, last_login_at
- [ ] Flask-Login; passwords hashed with argon2 (`argon2-cffi`); login, logout and change-password pages; generic error messages (no user enumeration); login rate-limited
- [ ] `magic-collector create-user [--admin]` CLI; self sign-up behind setting `allow_signup` (default false)
- [ ] `AUTH_MODE=local-single-user` skips login and uses one built-in local user; startup refuses this mode when `host` is not loopback
- [ ] Card, set and search pages are public; every other route requires login (a test lists all routes and checks each is either explicitly public or login-protected) (C11)
- [ ] Test client fixture logs in by default; tests for login, logout, wrong password, rate limit, single-user mode
- [ ] `docs/user/accounts.md` written
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

