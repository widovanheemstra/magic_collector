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
uv run pip-audit                    # known-vulnerability audit of the dependencies
uv run pre-commit run --all-files   # ruff, ruff-format, uv lock --check, whitespace, large files, gitleaks
uv run pre-commit install           # run the hooks on every commit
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

The pattern below was established by ticket 01 (`.scratch/updates-and-features/issues/01-test-harness.md`). Follow it for every new test.

- **Seam**: the Flask test client against a throwaway SQLite database. Tests assert **external behavior only** — status codes, redirect targets, rendered HTML, JSON payloads, and resulting database state. Never assert on internal function calls.
- **Isolation**: `tests/conftest.py` builds the app with `create_app(Settings(_env_file=None, database_url=<temp file>, ...))`. Nothing reads the environment at import time. An autouse `fresh_db` fixture wipes every table found in `sqlite_master` (except `alembic_version`) and recreates the test user and their My Collection before every test. The schema itself comes from `migrate.upgrade_database()` (Alembic `upgrade head`), run once per test session. The real `magic_collector.db` is never touched; conftest asserts that at import time.
- **Login**: `fresh_db` also inserts the test user (`conftest.TEST_USER_ID`/`TEST_USERNAME`/`TEST_PASSWORD`). The `client` fixture is signed in as that user; `anon_client` is not; `client.login_as(id)` / `client.logout()` switch. Every route is private unless listed in `web/auth.PUBLIC_ENDPOINTS`; `tests/web/test_accounts.py` checks each route.
- **Seeding**: the `seed` fixture inserts fixture rows (`seed.set/card/user/binder/my_collection/quantity/deck`; owned rows default to the test user, pass `owner=` for another). The `sample_data` fixture is the canonical world most tests share: two sets, three cards, My Collection plus a custom "Favorites" binder with foil/non-foil quantities, and one deck whose card names all resolve in the cards table. The `db` fixture opens a connection for asserting database state after a request.
- **Domain unit tests**: `tests/domain/` tests every `domain/` module directly (pure functions, no database). New pure rules go in `domain/` with a test there; `domain/` may not import Flask, SQLAlchemy, sqlite3 or requests.
- **Pure-helper seam (secondary)**: pure helpers sanctioned by the spec (`domain.card_names.normalize_card_name` / `normalize_card_faces`, `domain.pricing.resolve_card_price`) get direct unit tests in `tests/web/test_a_prefix_cards.py`. Keep these few and prefer the test client for anything route-reachable.
- **Ingest-script & backfill seam**: functions with no HTTP route (`catalog_sync.store_cards` / `load_bulk`, `a_prefix_backfill.backfill_a_prefix_cards`, and the CLI commands) are called directly against the same throwaway database with the Scryfall HTTP transport faked (the `scryfall` fixture in `tests/conftest.py` patches `scryfall_client.requests.request`; never patch module functions); assert through rendered routes/JSON where possible.
- **JS seam (secondary)**: pure JS helpers behind the SPA router live in `src/magic_collector/static/js/` and expose themselves on `window`/`globalThis`. Their regression tests are `tests/js/*.test.mjs` on Node's built-in runner, executed by `tests/test_spa_js.py` so `uv run pytest` stays the single command (skipped when `node` is absent; zero npm dependencies). DOM-bound behavior (hover popup, SPA content swaps) is verified in the browser, not faked in tests.
- **Layout**: HTTP-seam tests live in `tests/web/` (one file per surface: `test_home.py`, `test_sets.py`, `test_card_detail.py`, `test_search.py`, `test_collection.py`, `test_collection_actions.py`, `test_decks.py`, `test_static_assets.py`, `test_a_prefix_cards.py`, `test_price_refresh.py`, `test_card_images.py`, `test_settings.py`, `test_input_validation.py`, `test_accounts.py`, `test_ownership.py`); `tests/services/` tests the service layer (preferences, catalog sync and bulk load, the collection and catalog services) with a `session` fixture, `tests/integrations/test_scryfall.py` covers the Scryfall client, `tests/test_config.py` the settings, `tests/test_db.py` and `tests/test_migrations.py` the database layer (engine/session/unit of work, Alembic baseline, adopting an old database, `db upgrade`; these call `db` and `migrate` directly because no route reaches them), `tests/js/` the browser helpers; add new files alongside, named for the surface.

## Architecture

This is a Flask app in the `src/magic_collector/` package (app factory `create_app(settings)`; see `docs/dev/architecture.md`). `legacy.py` is gone: every surface is a blueprint → service → repository stack. Surfaces: settings (`web/blueprints/settings.py` -> `services/preferences.py`, `database_stats.py` -> `repositories/settings.py` -> `models/`), sets/cards/card detail (`web/blueprints/catalog.py` -> `services/catalog.py` -> `repositories/cards.py`) the collection (`web/blueprints/collection.py` -> `services/collection.py`, `bulk_add.py`, `price_refresh.py` -> `repositories/collection.py`), selection mode (`selection.py` -> `services/selection.py`), decks (`decks.py` -> `services/deck_pages.py` for reads, `services/decks.py` for changes -> `repositories/decks.py`) and search (`search.py` -> `services/search.py` -> `repositories/search.py`); `site.py` holds the favicon and navigation context; accounts (`accounts.py` -> `services/accounts.py` -> `repositories/users.py`, login state and the login guard in `web/auth.py`); the pattern is in `docs/dev/adding-a-feature.md`. It is backed by a local SQLite database, with Scryfall as the external data source.

**Data flow.** The canonical store is SQLite (`magic_collector.db`, configurable via `DATABASE_URL`). The schema is owned by Alembic (`migrations/`, `schema.py`); `magic-collector db upgrade` creates it, or adopts an old database by stamping `0001_baseline`. `db.py` holds the SQLAlchemy engine; the A- prefix backfill gets its DB-API connection from `db.get_raw_connection()` (never `sqlite3.connect`, a test scans for it). Test/REPL code must run `migrate.upgrade_database(url)` before use. The app pulls from Scryfall on demand via `/fetch_sets` and `/fetch_cards/<set_code>`, then `services/catalog_sync` (`sync_sets`, `sync_set_cards`, `refresh_card`, `sync_missing_cards`, `load_bulk`) persists into SQLite. Every write of a Scryfall card to `cards` (set sync, single-card refresh, deck imports, the bulk loader) goes through `catalog_sync.upsert_card(session, ...)`; `store_cards()` / `store_card()` are thin wrappers that open their own `unit_of_work()`. Scryfall payloads are validated by the Pydantic models in `schemas/scryfall.py`; the typed functions in `integrations/scryfall.py` raise `ScryfallError` subclasses.

**Scryfall access.** Every call to `api.scryfall.com` goes through `magic_collector.integrations.scryfall.request(method, path, **kwargs)` (Flask-free, so the bulk loaders use it too). It sends `User-Agent: MagicCollector/<version>` and `Accept`, spaces calls with one process-wide limiter (500 ms for `/cards/search|named|random|collection`, 6 s for `/cards/manifest`, 100 ms otherwise), and waits max(30 s, `Retry-After`) on HTTP 429 with at most 2 retries, then raises `ScryfallRateLimited`. Network failures raise `ScryfallNetworkError` (both subclass `ScryfallError`). Bulk file downloads use `scryfall_client.download`. Never add a direct `requests` call to Scryfall; a test scans for `api.scryfall.com` outside the helper. Tests fake the transport by patching `scryfall_client.requests.request`; `conftest.py` makes the limiter and back-off instant.

**Key tables.**
- `sets`, `cards` — Scryfall mirror. Complex fields (`prices`, `legalities`, `image_uris`, `card_faces`) are `TEXT` columns typed `JsonText` in `schema.py`: the ORM reads them as dicts and lists. `domain` helpers accept both decoded values and JSON strings.
- `users` — accounts (ticket 28). `user_collection`, `collection_groups`, `decks` and `settings` carry `owner_id` (ticket 29): every repository query on them filters by owner (`repositories/ownership.py`); `owner=None` is an anonymous visitor who owns nothing; another user's row is a 404. Blueprints pass `web.auth.current_owner_id()` (private routes) or `viewer_id()` (public pages).
- `user_collection` — quantities keyed by `(owner_id, card_id, is_foil)`. The pool rules (foil split, binder membership, timestamps) live in `services/collection.py`: `get_quantities`, `add_to_pool`, `set_quantity`, `ensure_minimum`, `ensure_in_pool`, `remove_completely`.
- `decks`, `deck_cards` — deck lists with a `sideboard` flag. Deck routes validate card names against the `cards` table via `services/decks._sync_missing()` and parse pasted decklists via `parse_decklist_text()`.
- `card_legalities_history`, `card_prices_history` — append-only history written by `save_legalities_history` / `save_prices_history` on every card store.

**Pricing.** (pure rules live in `domain/pricing.py`) `price_from_json(prices_json, is_foil, currency)` extracts a card's own price from its JSON `prices` blob (handles foil/non-foil fallback); `resolve_card_price` adds the null-price fallback to the card's paper twin, and `services/pricing.price_with_fallback(session, name, prices, ...)` looks the twin up by normalized name when the card's own price is null. `get_card_price(card_data, ...)` wraps `price_from_json` for row-shaped card data. Collection and display values funnel through `services/pricing.py`.

**Price refresh rule.** Scryfall updates prices once a day, so `price_freshness.py` enforces a 24 h minimum per card using `cards.prices_updated_at` (UTC ISO, NULL = never refreshed). `upsert_card` sets it and keeps fresh prices; `/update_collection_prices` skips fresh cards and reports `skipped`; `/refresh_card/<id>` refreshes other data but keeps fresh prices. Users cannot force an earlier refresh.

**Collection sorting.** `view_collection_group()` (route `/collection/<group_id>`) accepts a `?sort=` query parameter with values `collector_number` (default), `color`, or `rarity`. The `sort_binder_cards()` helper (`domain/sorting.py`) handles the sorting logic. Color sort groups cards by MTG color (single-color → multi-color → colorless), then by rarity within each group, then by collector number. Rarity sort orders common → uncommon → rare → mythic. The `group_detail.html` template renders three toggle buttons (Collector, Color, Rarity) in the header bar.

**Tile images.** Deck and binder tiles take a URL, an upload, or a picked card. Uploads go through `storage/uploads.py` only (Pillow-checked JPEG/PNG/WebP/GIF, re-encoded, stored in `UPLOAD_DIR`, served by `/uploads/...`; see `docs/dev/security.md`): the picker reuses `/api/card_search` and stores the card's Scryfall `art_crop` URL (`set_tile_image` derives `image_card_id`). No card images are committed; a test fails if any image besides the app icons is tracked under `static/`.

**Double-faced cards.** Cards may have a `card_faces` JSON array instead of (or in addition to) top-level `image_uris`. Templates and `store_cards()` handle both shapes — preserve this when touching card-rendering code.

**Configuration.** All config is a typed `Settings` object (`config.py`, pydantic-settings) read from environment variables and `.env`. `docs/user/configuration.md` lists every setting and `.env.example` shows a local setup; a test keeps both in step with `Settings`. Debug mode is refused on a non-loopback host.

**Frontend.** Server-rendered Jinja2 templates in `src/magic_collector/templates/` extending `base.html`, with Bootstrap 5.1.3 and lucide vendored in `static/vendor/`. No build step, no JS framework, no inline JavaScript: page behaviour is in `static/js/pages/<page>.js`, data reaches it through `|tojson` JSON blocks, and buttons use `data-action` (see `docs/dev/frontend.md`).

## Notes for editing

- Card-name normalization (`A-` prefix stripping for Arena cards) lives in `domain/card_names.py`, shared by the services and the bulk loader script, so every ingest path uses the same rule.
- Schema changes need two things: a table/column change in `schema.py` and an Alembic revision in `src/magic_collector/migrations/versions/` (`uv run alembic revision --autogenerate -m "..."`, then review it). A test fails if `schema.py` and the migrated database differ.
- When adding routes that read/write the collection, call `services/collection.py` rather than issuing SQL — it handles the foil/non-foil split and timestamps. Wrap multi-step writes in `db.unit_of_work()`.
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
