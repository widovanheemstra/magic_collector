# AGENTS.md

## Commands

Install deps and run the web app (managed with uv; `uv sync` installs into a local `.venv`, exact versions are pinned in `uv.lock`):
```bash
uv sync
uv run app.py            # serves on http://127.0.0.1:5001 by default
```

Smoke-test the Scryfall API (standalone script, not part of the pytest suite):
```bash
uv run test_api.py
```

Run the test suite (pytest is a dev dependency; `testpaths` in `pyproject.toml` keeps the standalone script out of collection):
```bash
uv run pytest                       # whole suite
uv run pytest tests/test_sets.py    # single file
```

Elasticsearch indexing pipeline (requires a running ES cluster and `.env` configured — see `.env.example`):
```bash
uv run create_elk_index.py        # create the `mtg_cards` index with mappings
```

One-time (idempotent) backfill for stored "A-" card names (reads `.env` / `DATABASE`):
```bash
uv run backfill_a_prefix_cards.py
```

`main.py` is an unused stub from `uv init` — the real entry point is `app.py`.

## Testing

The pattern below was established by ticket 01 (`.scratch/updates-and-features/issues/01-test-harness.md`). Follow it for every new test.

- **Seam**: the Flask test client against a throwaway SQLite database. Tests assert **external behavior only** — status codes, redirect targets, rendered HTML, JSON payloads, and resulting database state. Never assert on internal function calls.
- **Isolation**: `tests/conftest.py` sets `DATABASE` to a temp file *before* importing `app` (app.py reads it once at import time, and `load_dotenv()` never overrides existing env vars) and makes Elasticsearch unreachable (nothing listens on port 1), so `/search` always exercises the SQLite path. An autouse `fresh_db` fixture wipes every table found in `sqlite_master` and re-runs `init_db()` — which recreates My Collection — before every test. The real `magic_collector.db` is never touched; conftest asserts that at import time.
- **Seeding**: the `seed` fixture inserts fixture rows (`seed.set/card/binder/my_collection/quantity/deck`). The `sample_data` fixture is the canonical world most tests share: two sets, three cards, My Collection plus a custom "Favorites" binder with foil/non-foil quantities, and one deck whose card names all resolve in the cards table. The `db` fixture opens a connection for asserting database state after a request.
- **Pure-helper seam (secondary)**: pure helpers sanctioned by the spec (`card_names.normalize_card_name` / `normalize_card_faces`, `app.resolve_card_price`) get direct unit tests in `tests/test_a_prefix_cards.py`. Keep these few and prefer the test client for anything route-reachable.
- **Ingest-script & backfill seam**: functions with no HTTP route (`load_bulk_cards.store_cards`, `app.backfill_a_prefix_cards`) are called directly against the same throwaway database with their Scryfall HTTP boundary mocked (`get_cards_by_set`, `get_card_from_scryfall`, `scryfall_client.requests.request`); assert through rendered routes/JSON where possible.
- **JS seam (secondary)**: pure JS helpers behind the SPA router live in `static/js/` and expose themselves on `window`/`globalThis`. Their regression tests are `tests/js/*.test.mjs` on Node's built-in runner, executed by `tests/test_spa_js.py` so `uv run pytest` stays the single command (skipped when `node` is absent; zero npm dependencies). DOM-bound behavior (hover popup, SPA content swaps) is verified in the browser, not faked in tests.
- **Layout**: one test file per surface (`test_home.py`, `test_sets.py`, `test_card_detail.py`, `test_search.py`, `test_collection.py`, `test_collection_actions.py`, `test_decks.py`, `test_static_assets.py`, `test_a_prefix_cards.py`, `test_scryfall_client.py`, `test_price_refresh.py`); add new files alongside, named for the surface.

## Architecture

This is a single-file Flask monolith (`app.py`, ~1700 lines) backed by a local SQLite database, with Scryfall as the external data source and optional Elasticsearch as a parallel search index.

**Data flow.** The canonical store is SQLite (`magic_collector.db`, configurable via `DATABASE` env var). `init_db()` creates/migrates all tables and is only invoked from the `__main__` block in `app.py` — importing the module does NOT run migrations, so test/REPL code must call `app.init_db()` explicitly. The app pulls from Scryfall on demand via `/fetch_sets` and `/fetch_cards/<set_code>`, then `store_sets()` / `store_cards()` persist into SQLite. Every write of a Scryfall card to `cards` (set sync, single-card refresh, deck imports, the bulk loader) goes through `card_store.upsert_card()`; `store_cards()` / `store_single_card()` are thin wrappers. The Elasticsearch scripts are independent of the Flask app — they download Scryfall bulk data directly and do not read from SQLite.

**Scryfall access.** Every call to `api.scryfall.com` goes through `scryfall_client.request(method, path, **kwargs)` (Flask-free, so the bulk loaders use it too). It sends `User-Agent: MagicCollector/<version>` and `Accept`, spaces calls with one process-wide limiter (500 ms for `/cards/search|named|random|collection`, 6 s for `/cards/manifest`, 100 ms otherwise), and waits max(30 s, `Retry-After`) on HTTP 429 with at most 2 retries, then raises `ScryfallRateLimited`. Network failures raise `ScryfallNetworkError` (both subclass `ScryfallError`). Bulk file downloads use `scryfall_client.download`. Never add a direct `requests` call to Scryfall; a test scans for `api.scryfall.com` outside the helper. Tests fake the transport by patching `scryfall_client.requests.request`; `conftest.py` makes the limiter and back-off instant.

**Key tables.**
- `sets`, `cards` — Scryfall mirror. Complex fields (`prices`, `legalities`, `image_uris`, `card_faces`) are stored as JSON strings; templates decode them with the `from_json` Jinja filter registered in `app.py`.
- `user_collection` — quantities keyed by `(card_id, is_foil)`. Helpers: `get_collection_quantity`, `get_collection_totals`, `add_to_collection`, `update_collection_quantity`.
- `decks`, `deck_cards` — deck lists with a `sideboard` flag. Deck routes validate card names against the `cards` table via `validate_cards_in_database()` and parse pasted decklists via `parse_decklist_text()`.
- `card_legalities_history`, `card_prices_history` — append-only history written by `save_legalities_history` / `save_prices_history` on every card store.

**Pricing.** `price_from_json(prices_json, is_foil, currency)` extracts a card's own price from its JSON `prices` blob (handles foil/non-foil fallback); `resolve_card_price` adds the null-price fallback to the card's paper twin, and `price_with_fallback(cursor, name, prices_json, ...)` looks the twin up by normalized name when the card's own price is null. `get_card_price(card_data, ...)` wraps `price_from_json` for row-shaped card data. Collection, deck and display value calculations funnel through `price_with_fallback` / `resolve_card_price`.

**Price refresh rule.** Scryfall updates prices once a day, so `price_freshness.py` enforces a 24 h minimum per card using `cards.prices_updated_at` (UTC ISO, NULL = never refreshed). `upsert_card` sets it and keeps fresh prices; `/update_collection_prices` skips fresh cards and reports `skipped`; `/refresh_card/<id>` refreshes other data but keeps fresh prices. Users cannot force an earlier refresh.

**Collection sorting.** `view_collection_group()` (route `/collection/<group_id>`) accepts a `?sort=` query parameter with values `collector_number` (default), `color`, or `rarity`. The `sort_collection()` helper and `parse_mana_cost()` helper in `app.py` handle the sorting logic. Color sort groups cards by MTG color (single-color → multi-color → colorless), then by rarity within each group, then by collector number. Rarity sort orders common → uncommon → rare → mythic. The `group_detail.html` template renders three toggle buttons (Collector, Color, Rarity) in the header bar.

**Double-faced cards.** Cards may have a `card_faces` JSON array instead of (or in addition to) top-level `image_uris`. Templates and `store_cards()` handle both shapes — preserve this when touching card-rendering code.

**Configuration.** All config is read from environment variables via `python-dotenv` at the top of `app.py` and the loader scripts. Defaults are in the README; `.env.example` shows a working local setup.

**Frontend.** Server-rendered Jinja2 templates in `templates/` extending `base.html` (Bootstrap 5 + Font Awesome via CDN). No build step, no JS framework.

## Notes for editing

- Card-name normalization (`A-` prefix stripping for Arena cards) lives in `card_names.py`, shared by `app.py` and both bulk loader scripts, so every ingest path uses the same rule.
- Schema changes belong in `init_db()`. There are no migrations — additive `ALTER TABLE` patterns inside `init_db()` (wrapped in try/except for "already exists") are the convention.
- When adding routes that read/write the collection, reuse the `*_collection*` helpers rather than issuing raw SQL — they handle the foil/non-foil split and timestamps.
- `pyproject.toml` is the authoritative dep list (managed with uv; exact versions pinned in `uv.lock`); `requirements.txt` was migrated away.

## Agent skills

### Issue tracker

Issues for this repo live as local Markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage roles map to default labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout — one root `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
