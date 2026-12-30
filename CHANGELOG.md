# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Collection overhaul

- **Collection page** opens with stat boxes (cards · unique, value, binders), then a **Binders** section, then a **By ⌄** table. The page subtitle and the "Binders & sets / All cards" toggle are gone.
- **Binders**: My Collection is no longer shown as a binder. The overview shows two rows of binders (three under each other on a phone), with "View all" when more exist. The filter box matches binder names only and sits with **New binder** in the section. **Select** mode deletes several binders at once; cards stay in My Collection.
- **By ⌄ table**: choose the perspective (Set, Rarity, Card type, Color identity) from the heading. Basic lands are their own Land rarity; a card with several types counts in each; colour identity has one row per exact combination. Every column but the icon sorts ascending, descending, then back to the default order. Rows open the matching cards in My Collection.
- **My Collection** (`/collection/owned`): every owned card in a 60-per-page grid with the advanced search on top, quantity steppers on each tile (off in selection mode) and selection mode. The old My Collection binder URL and `?view=cards` redirect here; its binder sort, list view and "Make deck" are not on the new page.
- **Selection mode**: new **Remove from collection** takes one copy of each selected card (non-foil first, else foil). **Delete from collection** still removes every copy.
- **Search**: the **Exact** colour mode now means the card has exactly the selected colours (it used to mean "at least these colours"). Special and bonus rarities are accepted as filters.
- **Static files** are linked with `?v=<version>`, so a changed stylesheet or script is never served stale by the service worker or the in-app navigation.
- Home combines total and unique cards in one stat box.

### Restructure and harden

The "restructure and harden" release: the app moved from one large `app.py` to a layered package, follows the Scryfall and Wizards rules, and is safe to run for more than one person.

### Upgrade notes

Do these steps once, in this order. **Back up first:** `cp magic_collector.db magic_collector.db.bak` and `cp -R instance instance.bak` (when it exists).

1. **Install with uv.** `requirements.txt` is gone. Run `uv sync`; start the app with `uv run magic-collector serve` (production server) or `uv run magic-collector run` (development server). `uv run app.py` still works.
2. **Upgrade the database.** The app no longer changes the schema on startup, and `run`/`serve` refuse a database that is behind. Run `uv run magic-collector db upgrade`. An existing database is adopted without data changes (stamped as `0001_baseline`), then upgraded. A database from before the single-pool collection is refused with instructions: start the previous release once first.
3. **Choose a login mode.** Every page except cards, sets and search now needs a login. Either set `AUTH_MODE=local-single-user` in `.env` (no login; only on `127.0.0.1`), or keep `AUTH_MODE=accounts` and create users with `uv run magic-collector create-user <name> --admin`. Your existing collection, binders, decks and settings now belong to the built-in user `local`; in accounts mode give it a password with `uv run magic-collector set-password local` to reach them.
4. **Move old uploads.** Uploaded tile images now live in `UPLOAD_DIR` (default `instance/uploads/`), not in `static/`. Run `uv run magic-collector move-uploads`. SVG uploads are no longer accepted: tiles that used one lose their image.
5. **Check `.env`.** Compare it with `.env.example` and [docs/user/configuration.md](docs/user/configuration.md). New settings: `AUTH_MODE`, `ALLOW_SIGNUP`, `LOCAL_USERNAME`, `INSTANCE_DIR`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `RATE_LIMIT_*`. Removed: the Elasticsearch settings and `SCRYFALL_USER_AGENT`. Off `127.0.0.1`, `SECRET_KEY` is required.

### Added

- Accounts: login, logout, change password, optional sign-up (`ALLOW_SIGNUP`), argon2id password hashes, rate-limited login, CLI `create-user` and `set-password`, and a no-login local single-user mode.
- Per-user data: each user has their own collection, binders, decks and settings. Another user's binder or deck looks exactly like a missing one: a binder link goes back to your collection with a message, a deck page answers 404, and deleting it changes nothing.
- Installable app: a **Log out** (or **Log in**) button in the phone tab bar, complete web manifest with a maskable icon, a service worker that caches only static files, an offline page, and a phone layout down to 360 px.
- Alembic migrations (`magic-collector db upgrade`) and the `magic-collector` command (`serve`, `run`, `db upgrade`, `load-bulk`, `backfill-a-prefix`, `move-uploads`, `create-user`, `set-password`).
- Documentation for users and developers (`docs/user/`, `docs/dev/`, ADRs 0001–0008, glossary), `CONTRIBUTING.md`, `SECURITY.md`.
- CI (ruff, mypy baseline and strict, pytest with a coverage floor, pip-audit, gitleaks, link check), Dependabot and pre-commit hooks.

### Changed

- All Scryfall calls go through one client with the required headers, Scryfall's rate limits and a back-off on HTTP 429. Prices are refreshed at most once per 24 hours per card.
- Card images are shown unaltered; art crops credit the artist. The Fan Content disclaimer and Scryfall credit are in every page footer.
- Security: CSRF protection on every state change; no state change over GET (currency, theme, card refresh and "make a deck" are POST now); a strict Content-Security-Policy with no inline scripts or styles; security headers and secure cookies; error pages never show internal details; rate limits on the Scryfall routes and the public JSON endpoints; Bootstrap, Lucide and the fonts are served from this site.
- Uploads are checked with Pillow, re-encoded and stored outside the code tree (`UPLOAD_DIR`), and served only to their owner. A tile image URL must be a Scryfall card image.
- Input is validated with Pydantic at every edge; invalid JSON input answers 400 with field errors.
- A Scryfall rate limit now answers HTTP 429 (was 200 with an error message).
- The code is a layered package in `src/magic_collector/` (web → services → repositories → models, plus pure `domain/`) on SQLAlchemy 2.
- `example/` moved to `docs/design/`; `scripts/test_api.py` renamed `scripts/smoke_scryfall_api.py`. `/theme-demo` is served only in debug mode.

### Removed

- Elasticsearch: search uses only the database.
- The bundled card image gallery for tiles (Wizards images must not be committed); pick a card's art or upload your own image instead.
- SVG tile uploads.
- `requirements.txt` (use `uv sync`).
