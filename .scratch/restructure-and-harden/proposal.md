# Proposal: restructure, refactor and harden magic_collector

Status: needs-triage (for discussion — no code changed yet)
Branch: `docs/restructure-proposal`
Date: 2026-12-28

When we agree on this proposal, it becomes `spec.md` in this folder, and the phases below become numbered tickets under `issues/`.

## Decisions so far

| # | Date | Decision | Effect on this proposal |
| :- | :--- | :--- | :--- |
| D1 | 2026-12-28 | **Docs stay plain Markdown in the repo.** No docs site for now. | §4a: MkDocs option dropped. Question 7 closed. |
| D2 | 2026-12-28 | **Elasticsearch is removed. SQLite is the only search store for now.** | §3: no `search/` backend abstraction and no `integrations/elasticsearch.py`. New phase 2a removes Elasticsearch. S9 goes away. Question 2 closed. |

---

## 1. Where we are now

| Area | Facts |
| :--- | :--- |
| Size | `app.py` is **4,865 lines** with **~70 routes** and ~150 functions. AGENTS.md still says "~1700 lines". |
| Templates | 19 templates. About **1,950 lines of inline JavaScript** in `<script>` blocks (`deck_view.html` 676, `base.html` 424, `_selection_mode.html` 320, …). Only 3 small JS files in `static/js/`. |
| Database access | **69 × `sqlite3.connect(DATABASE)`** spread over helpers and routes. Each one opens and closes by hand, with no `with`/`try-finally`. |
| Duplication | `store_cards`, `store_sets`, `save_*_history`, `get_scryfall_sets` exist in `app.py` **and** in `load_bulk_cards.py` (its docstring says "exact copy from app.py"). The Elasticsearch client setup exists 3 times (`app.py`, `create_elk_index.py`, `load_bulk_cards_to_elk.py`). `SCRYFALL_HEADERS` exists 2 times. |
| Schema | `init_db()` is ~280 lines of `CREATE TABLE` plus `ALTER TABLE` in `try/except`. There is no schema version. |
| Config | `load_dotenv()` and `os.getenv` run at import time. `DATABASE` is a module global. Tests must set env vars *before* `import app` (see `tests/conftest.py`). |
| Tests | **139 tests, all green** (1.3 s). They test at the HTTP seam (Flask test client + temp SQLite). This is our biggest asset: we can move code around under them without changing them much. |
| Tooling | No linter, formatter, type checker, CI, pre-commit, dependency audit or secret scan. No `.github/`. |
| Repo | Fork of `pazhukov/magic_collector` (`upstream` remote). `Agents.md` has the wrong case: `CLAUDE.md` imports `@AGENTS.md`. This works on macOS but not on Linux (CI, containers). |

Architecture context: I checked the aild-mcp Docs Repository (Version 0.2, commit 9f2db1d). All its principles and policies are Draft/Advisory and are about AI applications (model gateways, prompts, audit trails). This app has no AI components, so none of them apply. The general idea of AI-PRI-ENG-005 (well-defined interfaces) matches the layering below, but that is just a match, not a requirement.

---

## 2. Findings

### 2.1 Structure and maintainability

1. **One module does everything.** HTTP routing, SQL, Scryfall calls, Elasticsearch, pricing rules, deck-format rules, decklist parsing, file uploads, Jinja filters and schema migrations are all in `app.py`. Any new feature touches the same file, which causes merge conflicts and makes changes risky.
2. **No layers.** Routes contain raw SQL, and business rules (e.g. `compute_deck_warnings`, `price_with_fallback`) take a `cursor`. You can't reuse the logic without a database cursor.
3. **Code copied between ingest paths.** The bulk loader and the app can drift apart. Today they only share `card_names.py` and `search_text.py`.
4. **No app factory.** `app = Flask(__name__)` runs at import time, so config is fixed when the module loads. Tests work around this with environment tricks.
5. **The frontend logic lives in templates.** Inline JS can't be linted or unit-tested, and it blocks a strict Content-Security-Policy (see 2.2).

### 2.2 Security

The app has no authentication. That is fine **only if** it binds to `127.0.0.1` and has one user. Everything below matters as soon as it runs on a LAN, a NAS or the internet, and some of it matters even on localhost.

| # | Finding | Risk | Where |
| :- | :--- | :--- | :--- |
| S1 | **No CSRF protection** on any of ~35 POST endpoints (clear collection, delete all decks, bulk add, …). Any website you visit can send these requests to `127.0.0.1:5001`. | High | all POST routes |
| S2 | **State changes over GET**: `/set_currency/<c>`, `/set_theme/<t>`, `/refresh_card/<id>` (the last one also makes an outbound Scryfall call). These can be triggered by an `<img src>` tag. | Medium | `app.py:54`, `:67`, `:3536` |
| S3 | **SVG uploads are allowed** and served from `/static`. An SVG can contain script, so this is stored XSS. There is also no `MAX_CONTENT_LENGTH` and no content check (only the file extension). | High | `app.py:161-195` |
| S4 | **Exception text goes to the client** (`str(e)` in 15 responses; 21 bare `except Exception`). This leaks internals and hides bugs. | Medium | e.g. `update_deck` |
| S5 | **No `SECRET_KEY`, no security headers** (CSP, `X-Content-Type-Options`, `frame-ancestors`, `Referrer-Policy`). | Medium | app setup |
| S6 | **CDN assets have no SRI hash**, and `lucide@0` is a floating version. A compromised CDN or a new major release can inject or break JS. | Medium | `base.html:12-13,118-119` |
| S7 | **`DEBUG=True` in `.env.example`**. The Werkzeug debugger is a remote code execution console if `HOST` is ever `0.0.0.0`. There is no production WSGI server. | High if exposed | `.env.example`, `__main__` |
| S8 | **Old dependencies**: `requests==2.31.0` has known CVEs, fixed in 2.32.x (e.g. CVE-2024-35195). `flask==2.3.3` is one major version behind (3.1.x). There is no audit step. (`elasticsearch==8.11.0` is also old, but D2 removes it.) | Medium | `pyproject.toml` |
| S9 | ~~`ELASTICSEARCH_VERIFY_CERTS=false` turns off TLS checks and hides the warning.~~ Goes away with D2 (Elasticsearch removed). | — | `app.py:2085-2093` |
| S10 | 36 `innerHTML` assignments. The ones I checked use an `esc()` helper, but this depends on every developer remembering it. | Low (watch) | templates |

What is already good: SQL uses `?` parameters everywhere (the f-string queries only build placeholder lists or `WHERE` clauses from fixed fragments), uploads get a server-generated slug filename, and `.env`/the DB file have never been committed.

### 2.3 Robustness

1. **Connections leak when an exception happens** between `connect()` and `close()`. There are no transactions around multi-step writes. `PRAGMA foreign_keys` is off (SQLite's default), and WAL mode is not set.
2. **Migrations without versions.** `ALTER TABLE … except: pass` can't be ordered, rolled back or inspected.
3. **`print()` instead of `logging`.** There are no log levels and no request context.
4. **Scryfall client**: it has timeouts (good) but no retry/backoff and no shared rate limiter. Scryfall asks for 50–100 ms between requests.
5. **Deprecated APIs**: `datetime.utcnow()` (warnings in the test run).
6. No type hints, so editors and agents get little help.

---

## 3. Target structure

The idea: **a `src/` package with an app factory. Logic is in layers: pure domain → repositories (SQL) → services (orchestration) → web blueprints (HTTP). One integration module per external system. The CLI and the web app share the same services.**

```
magic_collector/
├── pyproject.toml              # src layout, [project.scripts]; no elasticsearch dependency (D2)
├── AGENTS.md  CLAUDE.md  README.md  GLOSSARY.md  SECURITY.md
├── .github/workflows/ci.yml    # lint, type, test, audit, secret scan
├── .pre-commit-config.yaml
├── docs/ adr/ agents/ features/
├── scripts/                    # one-off / smoke scripts (test_api.py moves here)
├── src/magic_collector/
│   ├── __init__.py             # create_app(config=None) -> Flask
│   ├── config.py               # Settings dataclass, built from env once and validated
│   ├── db.py                   # get_db() per request (flask.g), teardown close, transaction() ctx manager, PRAGMAs
│   ├── migrations/             # 0001_initial.sql, 0002_…  + runner using PRAGMA user_version
│   ├── domain/                 # PURE: no Flask, no sqlite, no requests
│   │   ├── card_names.py       # (moved) A- prefix normalization
│   │   ├── search_text.py      # (moved)
│   │   ├── mana.py             # parse_mana_cost, mana symbols, colour order
│   │   ├── pricing.py          # price_from_json, resolve_card_price
│   │   ├── sorting.py          # sort_collection, sort_binder_cards
│   │   ├── decklist.py         # parse_decklist_text, parse_bulk_add_line
│   │   └── deck_rules.py       # formats, compute_deck_warnings, grouping, curve
│   ├── repositories/           # SQL only; take a connection, return dicts/dataclasses
│   │   ├── cards.py  sets.py  collection.py  binders.py
│   │   ├── decks.py  settings.py  history.py
│   ├── services/               # use cases; the only layer routes and CLI call
│   │   ├── collection.py       # add / update / clear / bulk add / selection actions
│   │   ├── decks.py            # create/save draft, validate, add-to-collection
│   │   ├── catalog_sync.py     # Scryfall -> repositories (used by routes AND bulk loader)
│   │   └── search.py           # card search over SQLite (filters, paging, owned counts)
│   ├── integrations/
│   │   └── scryfall.py         # one client: headers, timeout, retry/backoff, rate limit
│   ├── web/
│   │   ├── blueprints/         # main, sets, cards, collection, binders, selection,
│   │   │                       # decks, search, settings, api
│   │   ├── filters.py          # from_json, strftime, mana_symbols
│   │   ├── context.py          # context processors, sidebar/nav
│   │   ├── uploads.py          # validated image upload (no SVG, size + magic-byte check)
│   │   ├── security.py         # CSRF, security headers, CSP
│   │   └── errors.py           # JSON/HTML error handlers, logging, no leaked exceptions
│   ├── cli.py                  # `flask --app magic_collector` commands:
│   │                           # init-db, migrate, load-bulk, backfill-a-prefix
│   ├── templates/              # (moved, unchanged at first)
│   └── static/
│       └── js/                 # inline <script> blocks extracted into modules, one per page
└── tests/
    ├── conftest.py             # create_app({"DATABASE": tmp})  # no Elasticsearch port-1 trick
    ├── web/                    # today's HTTP-seam tests (unchanged behaviour)
    ├── domain/                 # pure unit tests (cheap, many)
    ├── services/               # service tests against temp SQLite
    └── js/
```

### Why this shape

- **Easy to extend.** A new feature is one blueprint + one service + one repository + tests in each layer. `create_app` registers blueprints from a list, so you don't edit a 5,000-line file.
- **Reusable.** Domain functions are pure, so you can test them in isolation and reuse them (CLI, API, future jobs). The bulk loaders become thin CLI commands over `catalog_sync`, so the duplicated `store_cards` disappears.
- **Simpler search (D2).** `run_card_search` (~320 lines) mixes an Elasticsearch path with a SQLite fallback. With Elasticsearch removed, only the SQLite path stays, as `services/search.py`. We don't build a backend abstraction now (YAGNI). If search ever needs more, the first step is SQLite FTS5 behind the same service function, so routes don't change.
- **Testable config.** The app factory removes the "set env before import" trick in `conftest.py`.
- **Keep raw `sqlite3`.** I recommend that we do **not** add an ORM now. A repository layer over `sqlite3` with `row_factory = sqlite3.Row` gives most of the benefit with much less change. We can add SQLAlchemy Core later behind the repositories if needed.

---

## 4. Repo setup (tooling and safety nets)

| Item | Proposal |
| :--- | :--- |
| Lint + format | **ruff** (lint + format), config in `pyproject.toml`. Start with a sensible rule set (`E,F,I,B,UP,S,SIM`). `S` = bandit security rules. |
| Types | **mypy** (or pyright). Strict on `domain/` and `services/`, lenient elsewhere at first. |
| Tests | pytest + **pytest-cov**, with a coverage floor that only goes up. Node tests stay behind `test_spa_js.py`. |
| Pre-commit | The Python **pre-commit** framework: ruff, ruff-format, end-of-file/trailing-whitespace, check-added-large-files, **gitleaks**. (The `setup-pre-commit` skill is Husky/JS, so it doesn't fit here.) |
| CI | GitHub Actions on push/PR: `uv sync --locked`, ruff, mypy, pytest (with Node for JS tests), **pip-audit**, gitleaks. |
| Dependencies | Bump Flask 3.1.x, requests 2.32.x. Remove `elasticsearch` (D2). **Dependabot** for `uv` + GitHub Actions. |
| Branching | Protect `master`: PR required, CI must pass, no force-push. Branch names `feat/…`, `fix/…`, `refactor/…`, `docs/…`, `chore/…`. Optionally add the `git-guardrails-claude-code` hooks for agent sessions. |
| Docs | See §4a for the full user and developer documentation set. Rename `Agents.md` → `AGENTS.md`. Update the stale facts in AGENTS.md (line count, `main.py` that doesn't exist). Add `SECURITY.md` (supported deployment = localhost, how to report). Add ADRs for the decisions in §6. |
| Runtime | Add `waitress` (pure Python, cross-platform) as the production server. Default `DEBUG=False`. Refuse to start with debug on a non-loopback host. |
| Housekeeping | Move `test_api.py` to `scripts/`. Move `example/*.jsx` to `docs/design/`. Remove `theme-demo` from production routes (or put it behind debug). |

---

## 4a. Documentation for users and developers

The new setup must be documented for two audiences. Documentation is part of the work, not an afterthought: **each phase updates the docs it affects in the same PR**. A phase is not done until its docs are up to date.

**For users** (people who install and run the app):

| Document | Content |
| :--- | :--- |
| `README.md` | What the app does, screenshots, quick start (`uv sync`, first run, open the browser). Kept short; links to the guides below. |
| `docs/user/installation.md` | Requirements (Python, uv; Node only for running JS tests), install, upgrade, and how to back up and restore `magic_collector.db`. |
| `docs/user/configuration.md` | Every environment variable: meaning, default, allowed values. Generated from or checked against `config.py`, so it can't drift. `.env.example` matches it. |
| `docs/user/running.md` | Development vs. production mode (waitress), the supported deployment model and its security limits (see `SECURITY.md`), and the CLI commands (`init-db`, `migrate`, `load-bulk`, `backfill-a-prefix`). |
| `docs/user/features.md` | How to use collection, binders, selection mode, decks, search, import/export and settings. |
| `docs/user/troubleshooting.md` | Common problems: Scryfall errors and rate limits, failed migrations, port in use. |
| `SECURITY.md` | Supported deployment, what is and isn't protected, how to report a vulnerability. |
| `CHANGELOG.md` | User-visible changes per release, with upgrade notes when a migration or config change is needed (Keep a Changelog format). |

**For developers** (humans and agents who change the code):

| Document | Content |
| :--- | :--- |
| `CONTRIBUTING.md` | Dev setup, branch naming, commit style, PR checklist (tests, lint, types, docs updated), how to run CI checks locally (`pre-commit run --all-files`). |
| `docs/dev/architecture.md` | The layers (domain → repositories → services → web/CLI) and the rules between them (what may import what), a diagram, and the request lifecycle (app factory, per-request DB connection, error handling). |
| `docs/dev/adding-a-feature.md` | Step-by-step recipe: new blueprint + service + repository + migration + tests + docs, with a small worked example. This is the main "easy to extend" guide. |
| `docs/dev/database.md` | Schema overview, how to write and test a migration, conventions (JSON columns, foil/non-foil split, history tables). |
| `docs/dev/testing.md` | Test layers (web, services, domain, JS), fixtures (`seed`, `sample_data`, `db`), how to mock Scryfall. Moves the testing section from AGENTS.md here; AGENTS.md links to it. |
| `docs/dev/security.md` | Secure coding rules for this repo: CSRF on every state change, no state change over GET, uploads go through `web/uploads.py`, escape in JS (`textContent`/`esc()`), no exception text in responses, how to add a CSP-compatible script. |
| `docs/dev/frontend.md` | Where page JS lives, how templates and `static/js` modules connect, how to test JS helpers. |
| `docs/adr/` | One ADR per decision from §6. |
| `AGENTS.md` | Short and current: commands, layer rules, links to the docs above. No facts that go stale (such as line counts). |
| `GLOSSARY.md` | Kept up to date when new domain terms appear. |

**Checks so docs stay correct:**
- The PR template has a "docs updated" checkbox.
- CI checks Markdown links (e.g. `lychee` or `markdown-link-check`) and checks that every config variable in `config.py` appears in `configuration.md` and `.env.example`.
- Public functions in `domain/` and `services/` have docstrings (ruff `D` rules on those packages).
- Docs are plain Markdown in the repo and read on GitHub or in the editor (D1). No docs site for now.

---

## 5. Migration plan (incremental, always green)

Rule for every phase: **the 139 HTTP-seam tests keep passing**, URLs stay the same, and each phase is one or more small PRs. We use the strangler approach: move code out of `app.py` one piece at a time, and keep `app.py` as a thin compatibility shim until it is empty.

| Phase | Content | Behaviour change |
| :- | :--- | :--- |
| **0. Safety nets** | ruff/format (one formatting-only commit), pre-commit, CI, pip-audit, gitleaks, dependency bumps, `AGENTS.md` rename, SECURITY.md. | None |
| **1. Skeleton** | `src/` layout, `create_app()`, `config.py`, `db.py` (per-request connection + `transaction()`), `conftest.py` uses the factory. `app.py` re-exports for compatibility. | None |
| **2. Domain + integrations** | Move pure functions to `domain/` (with unit tests). Create one `scryfall.py`. The bulk loader calls shared code, so the duplicates are deleted. | None |
| **2a. Remove Elasticsearch (D2)** | Delete `create_elk_index.py`, `load_bulk_cards_to_elk.py`, `es_search_backend()` and the ES branch of `run_card_search`. Remove the `elasticsearch` dependency and the `ELASTICSEARCH_*` variables (`.env.example`, README, AGENTS.md, GLOSSARY.md). Tests: drop the port-1 setup in `conftest.py` and `test_bulk_elk_loader_prepares_normalized_names_and_faces`; check `test_search.py` for ES-specific cases. Keep `search_text.py` (the SQLite path uses it). Check that the SQLite path covers everything the ES path did (e.g. ranking, accent-insensitive matching) and list any gaps. | Small: search uses SQLite only. That is already what happens when ES is down. |
| **3. Repos, services, blueprints** | One surface per PR, in this order: settings → sets/cards → collection/binders → selection → decks → search. Templates change `url_for('x')` → `url_for('bp.x')`. | None (URLs same) |
| **4. Security hardening** | CSRF on all POSTs (and the JS `fetch` sends the token), GET→POST for state changes, safe uploads (no SVG, size limit, Pillow/magic-byte check), error handlers + logging, security headers, SRI / vendored assets. | Small: forms/fetch send a token. SVG upload rejected. |
| **5. Frontend extraction** | Move inline `<script>` blocks to `static/js/<page>.js`. Then turn on a strict CSP (`script-src 'self'`). | None |
| **6. Data robustness** | Versioned migrations (`PRAGMA user_version`; the first migration is the current schema and works on existing DBs), `foreign_keys=ON`, WAL, Scryfall retry/rate limit, type hints. | None |
| **7. Documentation pass** | Final review of all user and developer docs from §4a against the finished code. Write `CHANGELOG.md` upgrade notes for existing users (new install command, migrations, CSRF, removed SVG uploads). | None |

Documentation is updated **in every phase** (see §4a). Phase 0 adds the doc skeleton (`CONTRIBUTING.md`, `SECURITY.md`, `docs/user/`, `docs/dev/`, PR template). Phase 1 writes `architecture.md` and `configuration.md`. Phase 3 writes `adding-a-feature.md`. Phase 4 writes `docs/dev/security.md`. Phase 7 only checks that everything is complete.

Phases 0 and 1 are low risk and make the rest safer. If time is short, the **minimum security fix set** is S1, S2, S3, S7 (CSRF, GET→POST, no SVG + size limit, safe debug defaults). These are small and we could do them before phase 3.

---

## 6. Open questions for discussion

1. **Deployment target.** Is this local-only and single-user, or will it run on a LAN/NAS/internet? This decides whether we need **authentication** (e.g. a single-user login via Flask-Login) and how strict the hardening must be.
2. ~~**Elasticsearch.**~~ Decided (D2): removed; SQLite only for now.
3. **How many new dependencies?** Proposed: `flask-wtf` (CSRF), `waitress`, `pillow` (upload check); dev: `ruff`, `mypy`, `pytest-cov`, `pip-audit`, `pre-commit`. Optional: `pydantic` to validate JSON request bodies. Is that acceptable, or do you prefer small hand-written helpers?
4. **ORM.** Do you agree to keep raw `sqlite3` with repositories (my recommendation), or do you want SQLAlchemy?
5. **Upstream fork.** Do you still want to merge changes from `pazhukov/magic_collector`? A big restructure makes upstream merges very hard.
6. **Issue tracker.** Keep local `.scratch/` tickets, or go back to GitHub Issues now that CI will be on GitHub anyway?
7. ~~**Docs format.**~~ Decided (D1): plain Markdown in the repo.
8. **ADRs to record** (if we agree): (a) app factory + layered package, (b) versioned SQL migrations, (c) removal of Elasticsearch, SQLite as the only search store (D2), (d) supported deployment and security model.
