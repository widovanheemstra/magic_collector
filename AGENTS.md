# AGENTS.md

## Commands

Install deps and run the web app (managed with uv; `uv sync` installs into a local `.venv`, exact versions are pinned in `uv.lock`):
```bash
uv sync
uv run magic-collector serve # waitress (production server) on http://127.0.0.1:5001 by default
uv run magic-collector run   # Flask dev server (or `uv run app.py`)
```

Smoke-test the Scryfall API (standalone script, not part of the pytest suite):
```bash
uv run scripts/smoke_scryfall_api.py
```

Time the main pages on a copy of a real database (ADR 0010: 200 ms server time per page; standalone, exits 1 when a page is over budget; see `docs/dev/testing.md`, Performance):
```bash
uv run scripts/profile_pages.py magic_collector.db
```

Run the test suite (pytest is a dev dependency; `testpaths` in `pyproject.toml` keeps the standalone script out of collection):
```bash
uv run pytest                       # whole suite
uv run pytest tests/web/test_sets.py    # single file
```

Lint, format, type-check, measure coverage and run the hooks (dev dependencies, ruff rules `E,F,I,B,UP,S,SIM` plus `D` (Google docstring style) on `domain/`, mypy lenient baseline plus a full `--strict` run over `domain/`, `schemas/`, `services/` and `storage/`, coverage floor `fail_under` in `pyproject.toml`):
```bash
uv run ruff check .                 # lint (add --fix for safe fixes)
uv run ruff format .                # format
uv run mypy                         # type-check src/magic_collector (lenient baseline)
uv run mypy --strict --follow-imports=silent src/magic_collector/domain src/magic_collector/schemas src/magic_collector/services src/magic_collector/storage  # strict pure layers
uv run pytest --cov                 # whole suite with coverage; fails below the floor
uv run pip-audit --skip-editable     # known-vulnerability audit; accepted findings and their --ignore-vuln flags: docs/dev/dependencies.md
uv run pre-commit run --all-files   # ruff, ruff-format, uv lock --check, whitespace, large files, gitleaks
uv run pre-commit install           # run the hooks on every commit
```
Type-check the browser scripts (dev-only Node tooling, Node 22 pinned by `.nvmrc`, TypeScript pinned by `package-lock.json`; strict JSDoc checks of `static/js/`, nothing is emitted; see `docs/dev/frontend.md`, Type checks):
```bash
npm ci                              # once, installs node_modules/
npm run typecheck                   # tsc --noEmit for tsconfig.json and tsconfig.sw.json, svelte-check for frontend/deck-builder
npm run build                       # build the Svelte deck builder into static/build/ (committed; ADR 0009, frontend.md)
```

Per-file ruff ignores in `pyproject.toml` carry a TODO ticket reference; remove them as the ticket lands. Python is `>=3.13`; `.python-version` pins 3.15.

Create or upgrade the database schema (the app never migrates on startup; `run` refuses to start on a database that is behind):
```bash
uv run magic-collector db upgrade
```

Create an account or reset a password (asks for the password; `--password-stdin` reads one line; see `docs/user/accounts.md`):
```bash
uv run magic-collector create-user <name> [--admin] [--email ...]
uv run magic-collector set-password <name>
```

One-time (idempotent) backfill for stored "A-" card names (reads `.env` / `DATABASE_URL`):
```bash
uv run magic-collector backfill-a-prefix
```

Move tile uploads from before ticket 23 out of `static/` into `UPLOAD_DIR` (idempotent):
```bash
uv run magic-collector move-uploads
```

The entry point is the `magic-collector` command (`magic_collector.cli:main`); `app.py` is a compatibility shim. Run `uv sync` once after pulling so the command is installed.

## Testing

Full guide: `docs/dev/testing.md`. The rules that matter most:

- **Seam**: the Flask test client against a throwaway SQLite database (`tests/web/`, one file per surface). Assert external behavior only (status codes, redirects, HTML, JSON, resulting rows), never internal calls.
- **Isolation**: `tests/conftest.py` builds the app from `Settings(_env_file=None, ...)`; nothing reads the environment at import time, and the real `magic_collector.db` is never touched. The schema comes from `migrate.upgrade_database()` once per session; the autouse `fresh_db` empties every table and recreates the test user and their My Collection.
- **Login**: `client` is signed in as the test user (`conftest.TEST_USER_ID`), `anon_client` is not, `raw_client` sends no CSRF token; `client.login_as(id)` switches. Every route is private unless listed in `web/auth.PUBLIC_ENDPOINTS` (`test_accounts.py` checks each route); every owned route is checked against another user's ids (`test_ownership.py`).
- **Seeding**: `seed.set/card/user/binder/my_collection/quantity/deck` (owned rows default to the test user; pass `owner=`), and the shared `sample_data` world. `db` is a sqlite3 connection for asserting rows; `session` an SQLAlchemy session for `tests/services/`.
- **Domain**: `tests/domain/` tests every `domain/` module directly; `domain/` may not import Flask, SQLAlchemy, sqlite3 or requests.
- **Scryfall**: never called. The `scryfall` fixture patches `scryfall_client.requests.request` (never patch module functions); the limiter and back-off are instant.
- **JS**: pure helpers in `static/js/` are tested by `tests/js/*.test.mjs`, and the deck builder's `frontend/deck-builder/src/lib/*.ts` by `tests/js/deck-builder/*.test.ts`, on Node's built-in runner through `tests/test_spa_js.py` (skipped without `node`). The builder page and its view: `tests/web/test_deck_builder_view.py` (`conftest.builder_view(client, id)` reads a page's view); its routes: `test_deck_builder.py`. `tests/test_js_typecheck.py` runs the strict `tsc` check (skipped without `node` or without `npm ci`). DOM behaviour is checked in a browser.

## Architecture

This is a Flask app in the `src/magic_collector/` package (app factory `create_app(settings)`; see `docs/dev/architecture.md`). Every surface is a blueprint → service → repository stack. Surfaces: settings (`web/blueprints/settings.py` -> `services/preferences.py`, `database_stats.py` -> `repositories/settings.py` -> `models/`), sets/cards/card detail (`web/blueprints/catalog.py` -> `services/catalog.py` -> `repositories/cards.py`) the collection (`web/blueprints/collection.py` -> `services/collection.py`, `bulk_add.py`, `price_refresh.py` -> `repositories/collection.py`; `/collection/owned` uses `services/search.py`), selection mode (`selection.py` -> `services/selection.py`), decks (`decks.py` -> `services/deck_pages.py` for reads, `services/decks.py` for changes -> `repositories/decks.py`) and search (`search.py` -> `services/search.py` -> `repositories/search.py`); `site.py` holds the favicon and navigation context; accounts (`accounts.py` -> `services/accounts.py` -> `repositories/users.py`, login state and the login guard in `web/auth.py`); the pattern is in `docs/dev/adding-a-feature.md`. It is backed by a local SQLite database, with Scryfall as the external data source.

**Data flow.** The canonical store is SQLite (`magic_collector.db`, configurable via `DATABASE_URL`). The schema is owned by Alembic (`migrations/`, `schema.py`); `magic-collector db upgrade` creates it, or adopts an old database by stamping `0001_baseline`. `db.py` holds the SQLAlchemy engine; the A- prefix backfill gets its DB-API connection from `db.get_raw_connection()` (never `sqlite3.connect`, a test scans for it). Test/REPL code must run `migrate.upgrade_database(url)` before use. The app pulls from Scryfall on demand via `/fetch_sets` and `/fetch_cards/<set_code>`, then `services/catalog_sync` (`sync_sets`, `sync_set_cards`, `refresh_card`, `sync_missing_cards`, `load_bulk`) persists into SQLite. Every write of a Scryfall card to `cards` (set sync, single-card refresh, deck imports, the bulk loader) goes through `catalog_sync.upsert_card(session, ...)`; `store_cards()` / `store_card()` are thin wrappers that open their own `unit_of_work()`. Scryfall payloads are validated by the Pydantic models in `schemas/scryfall.py`; the typed functions in `integrations/scryfall.py` raise `ScryfallError` subclasses.

**Scryfall access.** Every call to `api.scryfall.com` goes through `magic_collector.integrations.scryfall.request(method, path, **kwargs)` (Flask-free, so the bulk loaders use it too). It sends `User-Agent: MagicCollector/<version>` and `Accept`, spaces calls with one process-wide limiter (500 ms for `/cards/search|named|random|collection`, 6 s for `/cards/manifest`, 100 ms otherwise), and waits max(30 s, `Retry-After`) on HTTP 429 with at most 2 retries, then raises `ScryfallRateLimited`. Network failures raise `ScryfallNetworkError` (both subclass `ScryfallError`). Bulk file downloads use `scryfall_client.download`. Never add a direct `requests` call to Scryfall; a test scans for `api.scryfall.com` outside the helper. Tests fake the transport by patching `scryfall_client.requests.request`; `conftest.py` makes the limiter and back-off instant.

**Key tables.**
- `sets`, `cards` — Scryfall mirror. Complex fields (`prices`, `legalities`, `image_uris`, `card_faces`) are `TEXT` columns typed `JsonText` in `schema.py`: the ORM reads them as dicts and lists. `domain` helpers accept both decoded values and JSON strings.
- `users` — accounts (ticket 28). `user_collection`, `collection_groups`, `decks` and `settings` carry `owner_id` (ticket 29): every repository query on them filters by owner (`repositories/ownership.py`); `owner=None` is an anonymous visitor who owns nothing; another user's row answers exactly like a missing one (mostly 404; a missing binder page redirects to `/collection`; deleting a missing deck or binder is a no-op). Blueprints pass `web.auth.current_owner_id()` (private routes) or `viewer_id()` (public pages).
- `user_collection` — quantities keyed by `(owner_id, card_id, is_foil)`. The pool rules (foil split, binder membership, timestamps) live in `services/collection.py`: `get_quantities`, `add_to_pool`, `set_quantity`, `ensure_minimum`, `ensure_in_pool`, `remove_completely`.
- `decks`, `deck_cards` — deck lists with a `sideboard` flag and an `is_commander` flag (at most two main-deck rows; set by the owner or a pasted `Commander` section, never guessed; rules in `domain/deck_rules.py`). Deck routes validate card names against the `cards` table via `services/decks._sync_missing()` and parse pasted decklists via `parse_decklist_text()`.
- `card_legalities_history`, `card_prices_history` — append-only history written by `save_legalities_history` / `save_prices_history` on every card store.

**Pricing.** (pure rules live in `domain/pricing.py`) `price_from_json(prices_json, is_foil, currency)` extracts a card's own price from its JSON `prices` blob (handles foil/non-foil fallback); `resolve_card_price` adds the null-price fallback to the card's paper twin, and `services/pricing.price_with_fallback(session, name, prices, ...)` looks the twin up by normalized name when the card's own price is null. Collection and display values funnel through `services/pricing.py`.

**Price refresh rule.** Scryfall updates prices once a day, so `domain/pricing.is_price_fresh` enforces a 24 h minimum per card using `cards.prices_updated_at` (UTC ISO, NULL = never refreshed). `upsert_card` sets it and keeps fresh prices; `/update_collection_prices` skips fresh cards and reports `skipped`; `/refresh_card/<id>` refreshes other data but keeps fresh prices. Users cannot force an earlier refresh.

**My Collection page.** `/collection/owned` shows the pool: `services/search.owned_cards_page` is the search page with owned forced on, rendered with the reusable `_card_grid.html` and `_pagination.html` macros (`docs/dev/frontend.md`). `/collection/<My Collection id>` redirects there.

**Collection perspectives.** `/collection?by=set|rarity|type|color` splits the pool into rows (`services/collection.breakdown`); the bucketing, names and default order are pure rules in `domain/perspectives.py` (basic lands are a Land rarity tier; a card counts in each main type; one row per exact color identity). Rows link to `/collection/owned` with the matching search; the search's "Exact" color mode means the identity equals the selection. `?sort=<column>&dir=asc|desc` orders the rows (`domain/sorting.py`: `breakdown_columns`, `parse_breakdown_sort`, `next_breakdown_sort`, `sort_breakdown_rows`); each header links to the next state (asc → desc → cleared) and invalid values fall back to the default order.

**Binder sorting.** `/collection/<binder_id>?sort=` takes `collector_number` (default), `color`, `rarity` or `price`; the rules are in `domain/sorting.py` (`sort_binder_cards`).

**Tile images.** Deck and binder tiles take a URL, an upload, or a picked card. Uploads go through `storage/uploads.py` only (Pillow-checked JPEG/PNG/WebP/GIF, re-encoded, stored in `UPLOAD_DIR`, served by `/uploads/...`; see `docs/dev/security.md`): the picker reuses `/api/card_search` and stores the card's Scryfall `art_crop` URL (`card_id_from_image_url` derives `image_card_id`). An `/uploads/` tile URL is accepted only when one of the same user's binders or decks already uses it (`services/tile_images.check_tile_url`), and a deleted or replaced upload file is removed after the commit once no row uses it (`released_uploads` → `web/uploads.discard`). No card images are committed; a test fails if any image besides the app icons is tracked under `static/`.

**Double-faced cards.** Cards may have a `card_faces` JSON array instead of (or in addition to) top-level `image_uris`. Templates and `store_cards()` handle both shapes — preserve this when touching card-rendering code.

**Configuration.** All config is a typed `Settings` object (`config.py`, pydantic-settings) read from environment variables and `.env`. `docs/user/configuration.md` lists every setting and `.env.example` shows a local setup; a test keeps both in step with `Settings`. Debug mode is refused on a non-loopback host.

**Frontend.** Server-rendered Jinja2 templates in `src/magic_collector/templates/` extending `base.html`, with Bootstrap 5.1.3 and lucide vendored in `static/vendor/`. No build step, no JS framework, with one exception: the deck builder (`/deck/<id>`, `/deck/new`) is a Svelte 5 + TypeScript component in `frontend/deck-builder/`, mounted in `templates/deck_builder.html` from the server's view (`services/deck_pages.builder_view`, JSON block `deck-builder-data`). `npm run build` builds it into `static/build/`; commit the output with the source, so `uv sync` and `serve` need no Node (CI fails when they differ; ADR 0009, `docs/dev/frontend.md`, Deck builder). Everywhere: no inline JavaScript: page behaviour is in `static/js/pages/<page>.js`, data reaches it through `|tojson` JSON blocks, and buttons use `data-action` (see `docs/dev/frontend.md`). Every script has `// @ts-check` and JSDoc types, checked by strict `tsc`; the shared globals and JSON answers are typed in `typings/globals.d.ts`. Reusable macros: `_card_grid.html`, `_pagination.html`, `_stats.html`. `url_for('static', ...)` adds `?v=<mtime>` (`web/static_versions.py`) so the cache-first service worker never serves a stale file.

## Notes for editing

- Card-name normalization (`A-` prefix stripping for Arena cards) lives in `domain/card_names.py`, shared by the services and the bulk loader script, so every ingest path uses the same rule.
- Schema changes need two things: a table/column change in `schema.py` and an Alembic revision in `src/magic_collector/migrations/versions/` (`uv run alembic revision --autogenerate -m "..."`, then review it). A test fails if `schema.py` and the migrated database differ.
- When adding routes that read/write the collection, call `services/collection.py` rather than issuing SQL — it handles the foil/non-foil split and timestamps. Wrap multi-step writes in `db.unit_of_work()`.
- Security rules for every change (login guard, owner scoping, CSRF, POST-only writes, no inline JS/CSS, uploads only via `storage/uploads.py`, no exception text in answers) are in `docs/dev/security.md`.
- `pyproject.toml` is the authoritative dep list (managed with uv; exact versions pinned in `uv.lock`); `requirements.txt` was migrated away.

## Docs and compliance

Docs: user guides in `docs/user/`, developer guides in `docs/dev/` (start with `architecture.md`), decisions in `docs/adr/`, design reference in `docs/design/`. Update the doc for any topic you change. See also `CONTRIBUTING.md` and `SECURITY.md`.

Scryfall and Wizards rules C1–C14 are binding (`docs/dev/compliance.md`; source terms in `docs/compliance/`). In short:
- Call Scryfall only through `integrations.scryfall.request()`; respect its rate limits and the 24 h price rule.
- Keep the Fan Content disclaimer in every page footer and the README.
- Never crop, stretch or alter a full card image; show artist credit with art crops.
- Never commit card images or Scryfall data; use no Wizards/Scryfall logos as branding.
- When online: card pages stay public and free; no open card-data API; no selling the content.

## Agent skills

### Issue tracker

Issues for this repo live as local Markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage roles map to default labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout — one root `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
