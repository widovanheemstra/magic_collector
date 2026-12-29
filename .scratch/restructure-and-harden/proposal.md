# Proposal: restructure, refactor and harden magic_collector

Status: accepted 2026-12-28 — superseded by [`spec.md`](spec.md) and the tickets in [`issues/`](issues/). Later decisions (D16+) are recorded in the spec only.
Branch: `docs/restructure-proposal`
Date: 2026-12-28

When we agree on this proposal, it becomes `spec.md` in this folder, and the phases below become numbered tickets under `issues/`.

## Decisions so far

| # | Date | Decision | Effect on this proposal |
| :- | :--- | :--- | :--- |
| D1 | 2026-12-28 | **Docs stay plain Markdown in the repo.** No docs site for now. | §4a. |
| D2 | 2026-12-28 | **Elasticsearch is removed. SQLite is the only search store for now.** | §3 has no search-backend abstraction. Phase 2a removes Elasticsearch. S9 goes away. |
| D3 | 2026-12-28 | **Deployment target: local AND online** (hosted as a website/app). | Authentication, hosting and production hardening are now required. See §2.2, the new phases 6 and 7, and question Q1. |
| D4 | 2026-12-28 | **Move to SQLAlchemy** (2.0 style), with **Alembic** for migrations. | §3: `models/` + repositories on SQLAlchemy. Alembic replaces the `PRAGMA user_version` plan. The schema can move to PostgreSQL later without rewriting queries. |
| D5 | 2026-12-28 | **Dependencies accepted. uv is the package manager. Pydantic for validation.** | §4 lists the full set. Pydantic is used at every boundary (config, HTTP input, Scryfall data). |
| D6 | 2026-12-28 | **No more merges from `pazhukov/magic_collector`. We go our own way.** | Phase 0 removes the `upstream` remote. See question Q3 about the licence. |
| D7 | 2026-12-28 | **Keep the local `.scratch/` issue tracker.** | No change to `docs/agents/issue-tracker.md`. |
| D8 | 2026-12-28 | **ADRs agreed.** | §6 lists the ADRs to write (0002–0008). |
| D9 | 2026-12-28 | **Multi-user: each user has their own collection, binders and decks, and can share things later** (sharing to be refined). | Ownership (`owner_id`) is designed in phase 3 and switched on in phase 6. See "Accounts and ownership" in §3. Q1 closed. |
| D10 | 2026-12-28 | **SQLite first, PostgreSQL later.** | Code must stay portable: no SQLite-only SQL outside `db.py`. CI gets a PostgreSQL job before the move. Q2 closed. |
| D11 | 2026-12-28 | **Local only for now.** Hosting platform to be decided later. | Phase 7 (hosting) is parked. Phases 0–6 still prepare for it. The relevant Scryfall and Wizards terms are in [`scryfall-and-wizards-terms.md`](../../docs/compliance/scryfall-and-wizards-terms.md). |
| D12 | 2026-12-28 | **"App" = a website that works like an app on phones** (responsive + installable PWA), not a native app. | New phase 5a (mobile/PWA). No token-based API needed. Q5 closed. |
| D13 | 2026-12-28 | **The names "Magic Collector" and the Kaldheim themes stay.** "Magic: The Gathering" is the registered word mark; "Magic" alone is only claimed as a logo design. | No rename. Branding rules C12 apply (plain-text name, no Wizards logos/symbols). Q6 closed. |
| D14 | 2026-12-28 | **The app must comply with the Scryfall API rules and the Wizards Fan Content Policy.** Compliance is a hard requirement, not advice. | New §2.3 with requirements C1–C14, each with a test or check. New phase 0a fixes the current violations first. ADR 0008. Every PR checks compliance. |
| D15 | 2026-12-28 | **Sharing is not defined yet.** | No sharing schema or routes. The ownership design (§3) leaves room for it. Q7 stays open. |

---

## 1. Where we are now

| Area | Facts |
| :--- | :--- |
| Size | `app.py` is **4,865 lines** with **~70 routes** and ~150 functions. AGENTS.md still says "~1700 lines". |
| Templates | 19 templates. About **1,950 lines of inline JavaScript** in `<script>` blocks (`deck_view.html` 676, `base.html` 424, `_selection_mode.html` 320, …). Only 3 small JS files in `static/js/`. |
| Database access | **69 × `sqlite3.connect(DATABASE)`** spread over helpers and routes. Each one opens and closes by hand, with no `with`/`try-finally`. |
| Duplication | `store_cards`, `store_sets`, `save_*_history`, `get_scryfall_sets` exist in `app.py` **and** in `load_bulk_cards.py` (its docstring says "exact copy from app.py"). The Elasticsearch client setup exists 3 times. `SCRYFALL_HEADERS` exists 2 times. |
| Schema | `init_db()` is ~280 lines of `CREATE TABLE` plus `ALTER TABLE` in `try/except`. There is no schema version. |
| Config | `load_dotenv()` and `os.getenv` run at import time. `DATABASE` is a module global. Tests must set env vars *before* `import app` (see `tests/conftest.py`). |
| Tests | **139 tests, all green** (1.3 s). They test at the HTTP seam (Flask test client + temp SQLite). This is our biggest asset: we can move code around under them without changing them much. |
| Tooling | uv is already used (`uv.lock`). No linter, formatter, type checker, CI, pre-commit, dependency audit or secret scan. No `.github/`. `.python-version` says 3.15, but `requires-python` says `>=3.11.9`. |
| External terms | Scryfall API rules and the Wizards Fan Content Policy apply. The current code breaks some Scryfall rules (rate limits, missing headers). See [`scryfall-and-wizards-terms.md`](../../docs/compliance/scryfall-and-wizards-terms.md), findings T1–T12. |
| Repo | Fork of `pazhukov/magic_collector` (`upstream` remote). **No licence file**, not now and not in the history (see Q3). `Agents.md` has the wrong case: `CLAUDE.md` imports `@AGENTS.md`. This works on macOS but not on Linux (CI, containers). |

Architecture context: the aild-mcp Docs Repository (Version 0.2, commit 9f2db1d) has only Draft/Advisory principles about AI applications. This app has no AI components, so none of them apply.

---

## 2. Findings

### 2.1 Structure and maintainability

1. **One module does everything.** HTTP routing, SQL, Scryfall calls, Elasticsearch, pricing rules, deck-format rules, decklist parsing, file uploads, Jinja filters and schema migrations are all in `app.py`. Any new feature touches the same file, which causes merge conflicts and makes changes risky.
2. **No layers.** Routes contain raw SQL, and business rules (e.g. `compute_deck_warnings`, `price_with_fallback`) take a `cursor`. You can't reuse the logic without a database cursor.
3. **Code copied between ingest paths.** The bulk loader and the app can drift apart. Today they only share `card_names.py` and `search_text.py`.
4. **No app factory.** `app = Flask(__name__)` runs at import time, so config is fixed when the module loads. Tests work around this with environment tricks.
5. **The frontend logic lives in templates.** Inline JS can't be linted or unit-tested, and it blocks a strict Content-Security-Policy (see 2.2).

### 2.2 Security

With D3 (online hosting), **every item below is required before the app goes online.** S1–S7 also matter for local use: S1 and S2 can be exploited from any website you visit, even when the app only listens on `127.0.0.1`.

| # | Finding | Risk | Where |
| :- | :--- | :--- | :--- |
| S1 | **No CSRF protection** on any of ~35 POST endpoints (clear collection, delete all decks, bulk add, …). | High | all POST routes |
| S2 | **State changes over GET**: `/set_currency/<c>`, `/set_theme/<t>`, `/refresh_card/<id>` (the last one also makes an outbound Scryfall call). An `<img src>` tag can trigger them. | Medium | `app.py:54`, `:67`, `:3536` |
| S3 | **SVG uploads are allowed** and served from `/static`. An SVG can contain script, so this is stored XSS. There is also no `MAX_CONTENT_LENGTH` and no content check (only the file extension). | High | `app.py:161-195` |
| S4 | **Exception text goes to the client** (`str(e)` in 15 responses; 21 bare `except Exception`). This leaks internals and hides bugs. | Medium | e.g. `update_deck` |
| S5 | **No `SECRET_KEY`, no security headers** (CSP, HSTS, `X-Content-Type-Options`, `frame-ancestors`, `Referrer-Policy`). | Medium | app setup |
| S6 | **CDN assets have no SRI hash**, and `lucide@0` is a floating version. | Medium | `base.html:12-13,118-119` |
| S7 | **`DEBUG=True` in `.env.example`**. The Werkzeug debugger is a remote code execution console when exposed. There is no production WSGI server. | High | `.env.example`, `__main__` |
| S8 | **Old dependencies**: `requests==2.31.0` has known CVEs, fixed in 2.32.x (e.g. CVE-2024-35195). `flask==2.3.3` is one major version behind (3.1.x). There is no audit step. | Medium | `pyproject.toml` |
| S9 | ~~`ELASTICSEARCH_VERIFY_CERTS=false` disables TLS checks.~~ Goes away with D2. | — | — |
| S10 | 36 `innerHTML` assignments. The ones I checked use an `esc()` helper, but this depends on every developer remembering it. | Low (watch) | templates |
| S11 | **No authentication or authorization.** Online, anyone who finds the URL can read, change and delete everything. | **Critical (online)** | whole app |
| S12 | **No rate limiting.** Online, this allows brute-forcing the login (once it exists) and lets anyone use our server to hammer Scryfall (`/fetch_cards`, `/refresh_card`, `/update_collection_prices`). Scryfall can block our IP for that. | High (online) | Scryfall-backed routes, login |
| S13 | **No session/cookie hardening** (`Secure`, `HttpOnly`, `SameSite`) and no proxy awareness (`ProxyFix`) for running behind a TLS reverse proxy. | Medium (online) | app setup |
| S14 | **Uploads are stored inside the code tree** (`static/group_images`, `static/deck_images`). A container redeploy loses them, and they are served with the same origin and rights as the app's own JS. | Medium (online) | `save_tile_image` |
| S15 | **No backups** and no restore procedure for the database or the uploads. | Medium (online) | operations |

What is already good: SQL uses `?` parameters everywhere, uploads get a server-generated slug filename, and `.env`/the DB file have never been committed.

### 2.3 Compliance requirements (binding, D14)

Source: [`scryfall-and-wizards-terms.md`](../../docs/compliance/scryfall-and-wizards-terms.md). Each requirement has a check, so compliance can't silently break. A requirement marked **now** applies to the app today, also when it runs locally. **Before public** means: before the repo or the site is public. The GitHub repo is already public, so the repo rules (C10) apply now.

| # | Requirement | From | When | How we check it |
| :- | :--- | :--- | :--- | :--- |
| C1 | All Scryfall HTTP calls go through **one client** (`integrations/scryfall.py`). No other module calls `api.scryfall.com`. | T1–T4 | now | ruff banned-API rule / CI grep: `requests` and the Scryfall host are only allowed in the client module. |
| C2 | Every request sends `User-Agent: MagicCollector/<version>` (version read from package metadata) and `Accept: application/json`. | Scryfall headers | now | Unit test on the client with a mocked transport. |
| C3 | Per-endpoint rate limits: ≥ 500 ms between calls to `/cards/search`, `/cards/named`, `/cards/random`, `/cards/collection`; ≥ 6 s for `/cards/manifest`; ≥ 100 ms for all others. One shared limiter per process (and, online, per server). | Scryfall rate limits | now | Unit test with a fake clock. |
| C4 | On HTTP 429: stop sending, wait at least 30 s (or `Retry-After` if longer), then retry a limited number of times; after that, fail the operation with a clear user message. Never retry in a tight loop. | Scryfall rate limits | now | Unit test: 429 → wait ≥ 30 s → retry; repeated 429 → error. |
| C5 | Cache Scryfall data for at least 24 h. Prices are refreshed at most once per 24 h per card (`prices_updated_at`); a refresh skips fresh cards. | Scryfall caching | now | Service test: second refresh within 24 h makes no HTTP call. |
| C6 | Large lookups use **bulk data**, not the API: bulk card loading, and (online) the daily price refresh for all users. The API is only for small, user-triggered actions (one set, one card, a short list). | Scryfall bulk data | now (loader), online (prices) | Bulk loader uses the bulk endpoint; documented thresholds in `docs/dev/scryfall.md`. |
| C7 | The footer of every page shows the Fan Content disclaimer, word for word: *"Magic Collector is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC."* plus *"Card data and images provided by Scryfall. Prices are estimates; no guarantee."* The README has the same text. | Fan Content Policy, Scryfall | now | Web test: every page template renders the exact disclaimer. |
| C8 | Card images are shown unaltered: no cropping of the artist/copyright line, no stretching, no filters, no watermarks or logos over them. Thumbnails scale the whole card (`object-fit: contain`) or use the Scryfall `small`/`thumb` size. | Scryfall images | now | CSS review checklist in `docs/dev/frontend.md`; visual check in the browser for each page that shows card images. |
| C9 | Where an `art_crop` is shown (e.g. deck tiles), the same view shows "Illustrated by <artist> · © Wizards of the Coast", or the full card image is visible in that view. | Scryfall images | now | Web test: deck tile with an art crop renders the artist credit. |
| C10 | **No Wizards card images or Scryfall data are committed to the repo.** Remove the 45 card images in `static/group_gallery/`; tile images come from Scryfall image URLs or user uploads. Add a CI check that rejects card-image files in `static/`. | Scryfall data, Fan Content Policy | now (repo is public) | CI: `check-added-large-files` + a path rule. History clean-up is decision Q8. |
| C11 | **Free access:** card, set and search pages work without login. Accounts are free. No payment, subscription, survey, or email registration is required to see card data. No feature that shows card data sits behind a paid tier. | Scryfall data, Fan Content Policy | online | Web test: anonymous client gets 200 on card/set/search pages. |
| C12 | **Branding:** the name is plain text, never in the Magic: The Gathering logo style; no Wizards logos, Planeswalker symbol or set symbols as app branding (app icon, manifest icons, header); no use of the Scryfall logo; nothing that suggests endorsement by Wizards or Scryfall. Mana and set symbols may be used to *describe cards*. | Fan Content Policy, Scryfall | now | Review of `static/` icons and `site.webmanifest`; checklist item in the PR template. |
| C13 | **Add value, no proxy:** public JSON endpoints return only what our UI needs (no bulk card-data export or open card API), and they are rate-limited. | Scryfall data | online | Review of the `api` blueprint; rate-limit tests. |
| C14 | **No money from the content itself:** ads, sponsorships or donations are allowed only if they don't block access; the app and its content are never sold or licensed. | Fan Content Policy | online | Documented in `SECURITY.md`/`docs/user/hosting.md`; owner decision before any monetisation. |

Also: the app shows card data only as Magic: The Gathering cards (no other games), and we follow a takedown request from Wizards or a block from Scryfall at once (documented in `docs/user/hosting.md`).

### 2.4 Robustness

1. **Connections leak when an exception happens** between `connect()` and `close()`. There are no transactions around multi-step writes. `PRAGMA foreign_keys` is off (SQLite's default), and WAL mode is not set.
2. **Migrations without versions.** `ALTER TABLE … except: pass` can't be ordered, rolled back or inspected.
3. **`print()` instead of `logging`.** There are no log levels and no request context.
4. **Scryfall client**: it has timeouts (good) but no retry/backoff and no shared rate limiter. Scryfall asks for 50–100 ms between requests. Scryfall's JSON is used without validation.
5. **Deprecated APIs**: `datetime.utcnow()` (warnings in the test run).
6. No type hints, so editors and agents get little help.

---

## 3. Target structure

The idea: **a `src/` package with an app factory. Logic is in layers: pure domain → repositories (SQLAlchemy) → services (use cases) → web blueprints and CLI. Pydantic validates data at every boundary. One integration module per external system.**

```
magic_collector/
├── pyproject.toml              # uv-managed; src layout; [project.scripts]; dependency groups
├── uv.lock
├── alembic.ini
├── Dockerfile  .dockerignore   # uv-based image, non-root user (phase 7)
├── AGENTS.md  CLAUDE.md  README.md  GLOSSARY.md  SECURITY.md  CONTRIBUTING.md  CHANGELOG.md
├── .github/workflows/ci.yml    # lint, type, test, audit, secret scan
├── .github/dependabot.yml      # uv + GitHub Actions
├── .pre-commit-config.yaml
├── docs/ adr/ agents/ features/ user/ dev/
├── scripts/                    # one-off / smoke scripts (test_api.py moves here)
├── migrations/                 # Alembic env.py + versions/ (0001 = baseline of today's schema)
├── src/magic_collector/
│   ├── __init__.py             # create_app(settings: Settings | None = None) -> Flask
│   ├── config.py               # pydantic-settings `Settings` (reads env/.env, validates, typed)
│   ├── db.py                   # SQLAlchemy engine + sessionmaker, session per request,
│   │                           # `unit_of_work()` context manager, SQLite PRAGMAs (FK, WAL)
│   ├── models/                 # SQLAlchemy 2.0 ORM models (Mapped[...] typed)
│   │   ├── card.py  set.py  collection.py  binder.py  deck.py
│   │   ├── history.py  setting.py  user.py
│   ├── domain/                 # PURE: no Flask, no SQLAlchemy, no requests
│   │   ├── card_names.py       # (moved) A- prefix normalization
│   │   ├── search_text.py      # (moved)
│   │   ├── mana.py             # parse_mana_cost, mana symbols, colour order
│   │   ├── pricing.py          # price_from_json, resolve_card_price
│   │   ├── sorting.py          # sort_collection, sort_binder_cards
│   │   ├── decklist.py         # parse_decklist_text, parse_bulk_add_line
│   │   └── deck_rules.py       # formats, compute_deck_warnings, grouping, curve
│   ├── repositories/           # queries only; take a Session, return models/DTOs
│   │   ├── cards.py  sets.py  collection.py  binders.py
│   │   ├── decks.py  settings.py  history.py  users.py
│   ├── schemas/                # Pydantic models
│   │   ├── requests.py         # validated HTTP input (forms + JSON bodies)
│   │   ├── responses.py        # JSON API output
│   │   └── scryfall.py         # validated Scryfall payloads (extra fields allowed)
│   ├── services/               # use cases; the only layer routes and CLI call
│   │   ├── collection.py       # add / update / clear / bulk add / selection actions
│   │   ├── decks.py            # create/save draft, validate, add-to-collection
│   │   ├── catalog_sync.py     # Scryfall -> repositories (routes AND bulk loader)
│   │   ├── search.py           # card search over the database (filters, paging, owned counts)
│   │   └── auth.py             # users, password hashing, login checks
│   ├── integrations/
│   │   └── scryfall.py         # one client: headers, timeout, 429 back-off, per-endpoint rate limits (T1–T4)
│   ├── storage/
│   │   └── uploads.py          # validated image upload to a configurable UPLOAD_DIR
│   ├── web/
│   │   ├── blueprints/         # main, auth, sets, cards, collection, binders, selection,
│   │   │                       # decks, search, settings, api, health
│   │   ├── validation.py       # helpers: parse request -> Pydantic schema, 400/422 on error
│   │   ├── filters.py          # from_json, strftime, mana_symbols
│   │   ├── context.py          # context processors, sidebar/nav
│   │   ├── security.py         # CSRF, security headers, CSP, cookie flags, ProxyFix, rate limits
│   │   └── errors.py           # JSON/HTML error handlers, logging, no leaked exceptions
│   ├── cli.py                  # `magic-collector` / `flask` commands:
│   │                           # db upgrade, load-bulk, backfill-a-prefix, create-user
│   ├── templates/              # (moved, unchanged at first)
│   └── static/
│       └── js/                 # inline <script> blocks extracted into modules, one per page
└── tests/
    ├── conftest.py             # create_app(Settings(database_url=tmp, ...)); no env tricks
    ├── web/                    # today's HTTP-seam tests (unchanged behaviour)
    ├── domain/                 # pure unit tests (cheap, many)
    ├── services/               # service tests against a temp SQLite DB
    ├── migrations/             # upgrade from an empty DB and from a copy of today's schema
    └── js/
```

### Why this shape

- **Easy to extend.** A new feature is one model change + Alembic revision + repository + service + Pydantic schema + blueprint + tests. `create_app` registers blueprints from a list, so you don't edit a 5,000-line file.
- **Reusable.** Domain functions are pure, so you can test them in isolation and reuse them (CLI, API, future jobs). The bulk loader becomes a thin CLI command over `catalog_sync`, so the duplicated `store_cards` disappears.
- **Simpler search (D2).** With Elasticsearch removed, only the SQLite path of `run_card_search` (~320 lines) stays, as `services/search.py`, written with SQLAlchemy queries. No backend abstraction now. If search needs more later, the next step is SQLite FTS5 (or PostgreSQL full-text search after a move) behind the same service function.
- **Testable config.** The app factory takes a `Settings` object, so tests no longer set env vars before import.

### SQLAlchemy and Alembic (D4)

- **SQLAlchemy 2.0, typed ORM** (`DeclarativeBase`, `Mapped[...]`, `select()`). Only `repositories/` build queries. Services get a session through a `unit_of_work()` context manager that commits or rolls back. This fixes the connection leaks and the missing transactions.
- **Plain SQLAlchemy, not Flask-SQLAlchemy (recommendation).** Services and the CLI must not need a Flask app context. `db.py` is about 40 lines: engine, `sessionmaker`, a request-scoped session (open on first use, close in `teardown_appcontext`), and an event listener that sets `PRAGMA foreign_keys=ON` and `journal_mode=WAL` for SQLite.
- **JSON columns** (`prices`, `legalities`, `image_uris`, `card_faces`) become the SQLAlchemy `JSON` type, so we decode them in Python and not in templates. The `from_json` filter can go away later.
- **ORM models are not Pydantic models.** We keep `models/` (persistence) and `schemas/` (validation/transport) separate. We don't use SQLModel: it couples the two and lags behind SQLAlchemy releases.
- **Database URL** comes from `Settings.database_url` (default `sqlite:///magic_collector.db`).
- **Ready for PostgreSQL (D10):** no raw SQLite-specific SQL outside `db.py` (no `INSERT OR REPLACE`, `PRAGMA`, `GROUP_CONCAT`, SQLite date functions). Use SQLAlchemy constructs (dialect-aware upsert helpers in one place), SQLAlchemy `JSON` columns, timezone-aware `DateTime` columns instead of text timestamps, and case-insensitive search through SQLAlchemy functions instead of SQLite `LIKE` behaviour. Before the move: a CI job that runs the test suite against PostgreSQL, and a CLI command that copies data from SQLite to PostgreSQL.
- **Migrations with Alembic:**
  - Revision `0001_baseline` reproduces today's schema exactly (checked with `alembic check` / autogenerate against a fresh `init_db()` database).
  - An **existing database** is adopted with `alembic stamp 0001_baseline`. A CLI command does this when it finds the old tables but no `alembic_version` table. Data is untouched.
  - A **new database** uses `alembic upgrade head`. `init_db()` and the `ALTER TABLE … except` blocks are deleted.
  - Tests run `upgrade head` on the temp DB, so the migrations themselves are tested on every run.
- **Raw SQL that is hard to translate** (e.g. the dynamic search `WHERE` builder) can use SQLAlchemy Core expressions. That is still parameterised and portable.

### Pydantic (D5)

| Boundary | Use |
| :--- | :--- |
| Configuration | `pydantic-settings` `Settings` class: types, defaults, allowed values (e.g. `currency: Literal["USD","EUR"]`), required `SECRET_KEY` in production. It replaces `python-dotenv` + `os.getenv`. `docs/user/configuration.md` is checked against it. |
| HTTP input | Each POST/JSON endpoint parses its body into a schema (`BulkAddRequest`, `SaveDeckDraft`, `SelectionAction`, …). Bad input gives a 400/422 with field errors, never a 500 or a stack trace (fixes S4). Quantities, ids and enum values are checked in one place. |
| HTTP output | JSON API responses are built from response schemas, so the API contract is explicit and stays stable. |
| External data | Scryfall responses are parsed into `schemas/scryfall.py` (with `extra="allow"`), so a changed or broken payload fails loudly at the edge and not deep inside `store_cards`. |
| Services | Services take and return plain typed objects (Pydantic models or dataclasses), not Flask `request` or ORM internals where that matters. |

### Accounts and ownership (D3, D9)

- **Login:** **Flask-Login** handles sessions. Passwords are hashed with **argon2** (`argon2-cffi`). The first admin user is created with the CLI (`magic-collector create-user --admin`). Self-service sign-up is a setting that is off by default.
- **Local use:** an explicit `AUTH_MODE=local-single-user` setting skips the login and uses one built-in local user. It only works when the app is bound to a loopback address. This keeps local use as simple as today.
- **Ownership:** every user-owned table gets an `owner_id` (FK to `users`): `user_collection`, binders (collection groups), binder memberships through their binder, `decks` (and `deck_cards` through their deck), user `settings` (currency, theme). The Scryfall mirror (`cards`, `sets`, history tables) stays **shared and global**.
- **Enforcement in one place:** repositories for owned data take the current owner as a required argument, and every query filters on it. There are no "get by id" calls without an owner. Tests check that user A can't read or change user B's data through any route (one parameterised test over all owned routes).
- **Public vs. private:** card, set and search pages are **public without login** (required by the Scryfall and Wizards terms, see T7). Personal pages and all changes need a login.
- **Migration of existing data:** an Alembic revision creates the first user and assigns all existing rows to them.
- **Sharing (later, to be refined):** design so that a share is a separate record (`shares`: item type, item id, owner, visibility such as *link* / *public*, optional token). Read-only share pages never expose the owner's other data. No schema for this until we refine it.
- **"My Collection" per user:** today `init_db()` creates one My Collection group. With accounts, each user gets their own when their account is created. ADR 0001 (single pool + binders as views) still holds, per user.

---

## 4. Repo setup (tooling and safety nets)

**uv is the only package manager (D5).** Every command in the docs and in CI is `uv …`. No `pip install`, no `requirements.txt`.

| Item | Proposal |
| :--- | :--- |
| Dependency management | `uv add` / `uv add --dev` to change deps; `uv lock` pins them in `uv.lock` (committed); `uv sync --locked` in CI and Docker so the lockfile must be up to date; `uv run <cmd>` for everything. `[project.scripts] magic-collector = "magic_collector.cli:main"`. Align `requires-python` with `.python-version` and test the lowest supported version in CI. |
| Runtime deps | `flask` 3.1.x, `sqlalchemy` 2.x, `alembic`, `pydantic` 2.x, `pydantic-settings`, `flask-wtf` (CSRF), `flask-login`, `argon2-cffi`, `flask-limiter` (S12), `requests` 2.32.x, `pillow` (upload check), `waitress` (production server). Removed: `elasticsearch` (D2), `python-dotenv` (pydantic-settings reads `.env`). |
| Dev deps (`[dependency-groups] dev`) | `pytest`, `pytest-cov`, `ruff`, `mypy` (+ `types-requests`), `pip-audit`, `pre-commit`. |
| Lint + format | **ruff** (lint + format), config in `pyproject.toml`. Rules `E,F,I,B,UP,S,SIM` (`S` = bandit security rules), plus `D` (docstrings) on `domain/` and `services/`. |
| Types | **mypy** with the Pydantic and SQLAlchemy 2.0 typing. Strict on `domain/`, `services/`, `schemas/`; lenient elsewhere at first. |
| Tests | pytest + **pytest-cov**, with a coverage floor that only goes up. Node tests stay behind `test_spa_js.py`. |
| Pre-commit | The Python **pre-commit** framework: ruff, ruff-format, `uv lock --check`, end-of-file/trailing-whitespace, check-added-large-files, **gitleaks**. |
| CI | GitHub Actions with `astral-sh/setup-uv`: `uv sync --locked`, ruff, mypy, pytest (with Node for JS tests), `alembic check`, `uv run pip-audit`, gitleaks, Markdown link check. Later: build the Docker image. |
| Updates | **Dependabot** with `package-ecosystem: uv` and `github-actions`, weekly. |
| Branching | Protect `master`: PR required, CI must pass, no force-push. Branch names `feat/…`, `fix/…`, `refactor/…`, `docs/…`, `chore/…`. Optionally add the `git-guardrails-claude-code` hooks for agent sessions. |
| Docs | See §4a. Rename `Agents.md` → `AGENTS.md` and remove stale facts. Add the ADRs from §6. |
| Fork (D6) | Remove the `upstream` remote. On GitHub, detach the repo from the fork network (repository Settings → Danger Zone if the option is there, otherwise via GitHub Support), so PRs no longer target upstream by default. Sort out the licence first (Q3). |
| Housekeeping | Move `test_api.py` to `scripts/`. Move `example/*.jsx` to `docs/design/`. Remove the 45 committed card images from `static/group_gallery/` (T9). Put `theme-demo` behind debug. |

---

## 4a. Documentation for users and developers

The new setup must be documented for two audiences. Documentation is part of the work, not an afterthought: **each phase updates the docs it affects in the same PR**. A phase is not done until its docs are up to date. All docs are plain Markdown in the repo (D1).

**For users** (people who install, host and use the app):

| Document | Content |
| :--- | :--- |
| `README.md` | What the app does, screenshots, quick start (`uv sync`, `uv run magic-collector db upgrade`, create a user, run, open the browser). Kept short; links to the guides below. |
| `docs/user/installation.md` | Requirements (Python, uv; Node only for JS tests), install, upgrade (`uv sync` + `db upgrade`), adopting an existing database, backup and restore. |
| `docs/user/configuration.md` | Every setting: meaning, default, allowed values. Checked against `config.py` in CI, so it can't drift. `.env.example` matches it. |
| `docs/user/running-locally.md` | Development vs. production mode, local single-user setup, CLI commands. |
| `docs/user/hosting.md` | Running online: Docker image, reverse proxy with TLS, required settings (`SECRET_KEY`, `database_url`, `UPLOAD_DIR`), volumes, backups, health check, upgrading with migrations. |
| `docs/user/accounts.md` | Creating users, logging in, changing passwords, admin tasks. |
| `docs/user/features.md` | How to use collection, binders, selection mode, decks, search, import/export and settings. |
| `docs/user/troubleshooting.md` | Scryfall errors and rate limits, failed migrations, port in use, login problems. |
| `SECURITY.md` | Supported deployments (local, online behind TLS), what is and isn't protected, how to report a vulnerability. |
| `CHANGELOG.md` | User-visible changes per release, with upgrade notes when a migration or config change is needed (Keep a Changelog format). |

**For developers** (humans and agents who change the code):

| Document | Content |
| :--- | :--- |
| `CONTRIBUTING.md` | Dev setup with uv, branch naming, commit style, PR checklist (tests, lint, types, migration, docs updated), running CI checks locally (`uv run pre-commit run --all-files`). |
| `docs/dev/architecture.md` | The layers (domain → repositories → services → web/CLI), which layer may import which, a diagram, and the request lifecycle (app factory, session per request, unit of work, auth, error handling). |
| `docs/dev/adding-a-feature.md` | Step-by-step recipe: model → Alembic revision → repository → service → Pydantic schema → blueprint → tests → docs, with a small worked example. This is the main "easy to extend" guide. |
| `docs/dev/database.md` | Models overview, how to write, review and test an Alembic revision, conventions (JSON columns, foil/non-foil split, history tables), SQLite vs. PostgreSQL notes. |
| `docs/dev/validation.md` | How to define request/response schemas, error format for 400/422, validating Scryfall data. |
| `docs/dev/dependencies.md` | uv workflow: adding/upgrading/removing deps, dependency groups, lockfile rules, Dependabot PRs, `pip-audit`. |
| `docs/dev/testing.md` | Test layers (web, services, domain, migrations, JS), fixtures (`seed`, `sample_data`, `db`, logged-in client), mocking Scryfall. Moves the testing section from AGENTS.md here; AGENTS.md links to it. |
| `docs/dev/security.md` | Secure coding rules: auth required on every route unless marked public, CSRF on every state change, no state change over GET, input via Pydantic schemas, uploads via `storage/uploads.py`, escape in JS (`textContent`/`esc()`), no exception text in responses, CSP-compatible scripts. |
| `docs/dev/compliance.md` | Requirements C1–C14 in short, with a "do / don't" list for developers (Scryfall calls only via the client, image rules, disclaimer, no committed card images, free access). Links to `scryfall-and-wizards-terms.md`, which moves to `docs/compliance/` when this proposal becomes the spec. |
| `docs/dev/frontend.md` | Where page JS lives, how templates and `static/js` modules connect, CSRF token in `fetch`, testing JS helpers. |
| `docs/adr/` | ADRs 0002–0006 (§6). |
| `AGENTS.md` | Short and current: commands, layer rules, links to the docs above. No facts that go stale (such as line counts). |
| `GLOSSARY.md` | Kept up to date when new domain terms appear (e.g. *user*, *owner* once accounts exist). |

**Checks so docs stay correct:**
- The PR template has a "docs updated" checkbox and a "complies with C1–C14 (Scryfall / Wizards terms)" checkbox.
- `AGENTS.md` states the compliance rules in short, so agents follow them too.
- CI checks Markdown links and checks that every field of `Settings` appears in `configuration.md` and `.env.example`.
- Public functions in `domain/` and `services/` have docstrings (ruff `D` rules).

---

## 5. Migration plan (incremental, always green)

Rule for every phase: **the 139 HTTP-seam tests keep passing**, URLs stay the same, and each phase is one or more small PRs. We use the strangler approach: move code out of `app.py` one piece at a time, and keep `app.py` as a thin compatibility shim until it is empty. Once login exists (phase 6), the test client fixture logs in by default.

| Phase | Content | Behaviour change |
| :- | :--- | :--- |
| **0. Safety nets** | uv workflow tidy-up (`requires-python`, dependency groups, `[project.scripts]`), ruff/format (one formatting-only commit), mypy baseline, pre-commit, CI, pip-audit, gitleaks, Dependabot, dependency bumps (Flask 3.1, requests 2.32), `AGENTS.md` rename, remove `upstream` remote, licence decision (Q3), doc skeleton. | None |
| **0a. Compliance fixes now (D14)** | Small, targeted fixes in today's code, before the big move: one shared Scryfall helper in `app.py` with correct headers, per-endpoint pauses and 429 back-off (C2–C4, also used by `load_bulk_cards.py`); 24-hour price-refresh rule (C5); footer and README disclaimer (C7); fix image cropping (C8) and add artist credit for art crops (C9); remove the 45 gallery card images and replace the gallery with Scryfall image URLs (C10); check icons and manifest (C12). Tests for each. Phase 2 later moves this helper into `integrations/scryfall.py` (C1). | Disclaimer in footer; price refresh skips cards updated in the last 24 h; built-in gallery images replaced. |
| **1. Skeleton** | `src/` layout, `create_app()`, pydantic-settings `Settings`, logging, SQLAlchemy `db.py` (engine, session per request, `unit_of_work()`, SQLite PRAGMAs), Alembic with `0001_baseline` + `stamp` for existing DBs, `conftest.py` uses the factory and `upgrade head`. `app.py` re-exports for compatibility; old `sqlite3` code keeps working against the same file during the move. | None |
| **2. Domain + integrations** | Move pure functions to `domain/` (with unit tests). One `integrations/scryfall.py` with Pydantic-validated payloads, correct headers, per-endpoint rate limits, 429 back-off and a 24-hour price-refresh rule (fixes T1–T5). The bulk loader becomes a CLI command over shared code; the duplicates are deleted. | None |
| **2a. Remove Elasticsearch (D2)** | Delete `create_elk_index.py`, `load_bulk_cards_to_elk.py`, `es_search_backend()` and the ES branch of `run_card_search`. Remove the dependency and the `ELASTICSEARCH_*` variables (`.env.example`, README, AGENTS.md, GLOSSARY.md). Tests: drop the port-1 setup and `test_bulk_elk_loader_prepares_normalized_names_and_faces`; check `test_search.py` for ES-specific cases. Keep `search_text.py`. List any feature gaps of the SQLite path (e.g. ranking, accent-insensitive matching). | Small: search uses SQLite only, which is already what happens when ES is down. |
| **3. Models, repos, services, blueprints** | One surface per PR, in this order: settings → sets/cards → collection/binders → selection → decks → search. Each PR adds the ORM models, repository, service, Pydantic request/response schemas and blueprint for that surface, and deletes the matching `sqlite3` code. Templates change `url_for('x')` → `url_for('bp.x')`. | Invalid input now gets a clear 400/422 instead of a 500. |
| **4. Security hardening** | CSRF on all POSTs (JS `fetch` sends the token), GET→POST for state changes, safe uploads (no SVG, size limit, Pillow check, configurable `UPLOAD_DIR` outside the code tree), error handlers, security headers, cookie flags, SRI or vendored assets, rate limits on Scryfall-backed routes. | Small: forms/fetch send a token. SVG upload rejected. |
| **5. Frontend extraction** | Move inline `<script>` blocks to `static/js/<page>.js`. Then turn on a strict CSP (`script-src 'self'`). Fix image handling per T10 (no cropping of full card images; artist credit with art crops). Add the Fan Content disclaimer to the footer (T6). | Footer disclaimer. |
| **5a. Mobile / PWA (D12)** | Responsive layouts for all pages (tables, deck builder and selection mode on small screens; touch-friendly targets; the hover preview gets a tap alternative). Complete `site.webmanifest` (name, `start_url`, `display: standalone`, theme colours, icons). A small service worker that caches the app shell and static assets only, never personal data or POST responses, plus an offline page. Note: installing a PWA needs HTTPS (localhost is allowed). | Installable on phones. |
| **6. Accounts and ownership (D9)** | `User` model, Flask-Login, argon2 hashing, login/logout/change-password pages, `create-user` CLI, optional sign-up setting, `AUTH_MODE=local-single-user`. `owner_id` on owned tables + Alembic revision that assigns existing data to the first user. Owner-scoped repositories, public card/set/search pages, cross-user access tests, login rate limit. | Online: users log in. Local: unchanged in single-user mode. |
| **7. Hosting (parked, D11)** | Choose the platform first. Then: Dockerfile (official uv image, `uv sync --locked --no-dev`, non-root, waitress), `ProxyFix` + HSTS behind a TLS reverse proxy, `/health` endpoint, structured logs, persistent volumes for DB and uploads, backup/restore procedure (SQLite online backup, or managed PostgreSQL per Q2), production settings check at startup (no debug, `SECRET_KEY` set), PostgreSQL move (D10), scheduled daily price refresh from Scryfall bulk data (T5), branding check (T8), GDPR basics (privacy policy, account deletion/export). | New deployment option. Local use unchanged. |
| **8. Documentation pass** | Final review of all docs from §4a against the finished code. `CHANGELOG.md` upgrade notes (uv commands, `db upgrade`/stamp, login, CSRF, removed SVG uploads, removed Elasticsearch). | None |

Documentation is updated **in every phase** (see §4a). Phase 0 adds the doc skeleton (`CONTRIBUTING.md`, `SECURITY.md`, `docs/user/`, `docs/dev/`, PR template). Phase 1 writes `architecture.md`, `configuration.md`, `database.md` and `dependencies.md`. Phase 3 writes `adding-a-feature.md` and `validation.md`. Phase 4 writes `docs/dev/security.md`. Phase 6 writes `accounts.md`. Phase 7 writes `hosting.md`. Phase 8 only checks that everything is complete.

**Phase 0a goes first,** because the app breaks the Scryfall rules today. **Nothing goes online before phases 4, 5 and 6 are done and C11, C13 and C14 are met.** Locally, the most important quick security fixes (S1, S2, S3, S7) are small and can go in before phase 3 if we want protection sooner.

---

## 6. ADRs to write (D8)

Written in the style of `docs/adr/0001-…` (context and decision, considered options, consequences):

| ADR | Decision |
| :- | :--- |
| 0002 | App factory and layered package (domain → repositories → services → web/CLI). |
| 0003 | SQLAlchemy 2.0 ORM + Alembic migrations, plain SQLAlchemy (not Flask-SQLAlchemy), ORM models separate from Pydantic schemas. |
| 0004 | Remove Elasticsearch; the database is the only search store. |
| 0005 | Supported deployments (local and online) and the security model: authentication, CSRF, CSP, uploads, rate limits. |
| 0006 | Pydantic at the boundaries (settings, HTTP input/output, Scryfall data) and uv as the only package manager. |
| 0007 | Multi-user ownership: owned vs. shared tables, owner-scoped repositories, public card pages, local single-user mode. |
| 0008 | Compliance with the Scryfall API rules and the Wizards Fan Content Policy as hard requirements (C1–C14), and how they are checked. |

---

## 7. Open questions

1. ~~**Q1. One owner or many users?**~~ Decided (D9): multi-user, each user has their own data; sharing to be refined.
2. ~~**Q2. Database for online hosting.**~~ Decided (D10): SQLite first, PostgreSQL later.
3. **Q3. Licence (open).** The repo has **no licence file**, and neither did the original upstream history. Without a licence, the original author keeps all rights to their code. Before we publish or host this version, we should either (a) ask the original author to add a licence (or give written permission), or (b) make sure that their code is fully replaced. Which licence do you want for your own version? I am not a lawyer, so check this if it matters to you.
4. **Q4. Hosting platform (open, parked by D11).** Decide later. The terms that apply are summarised in [`scryfall-and-wizards-terms.md`](../../docs/compliance/scryfall-and-wizards-terms.md).
5. ~~**Q5. "App".**~~ Decided (D12): a website that works like an app on phones (PWA).
6. ~~**Q6. Product name and branding.**~~ Decided (D13): names stay; branding rules C12 apply.
7. **Q7. Sharing (open, D15).** What can be shared (decks, binders, the whole collection, wishlists), with whom (link, public, other users), and can others copy a shared deck into their own account? Not defined yet.
8. **Q8. Card images in the public git history (new).** The 45 card images are already on GitHub (`origin/master`, `origin/feature/updates-and-features`). Phase 0a removes them from the current tree. Removing them from the **history** as well needs a history rewrite (e.g. `git filter-repo`) and a **force push**, which changes every commit hash and breaks existing clones and the fork link. Do you want that, or is removing them going forward enough for you?
