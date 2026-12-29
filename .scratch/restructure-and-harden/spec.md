# Spec: restructure, refactor and harden magic_collector

Status: accepted (2026-12-28)
Tickets: [`issues/`](issues/) (01–31)
Background and findings: [`proposal.md`](proposal.md) (history of the discussion; this spec wins where they differ)
Compliance source: [`scryfall-and-wizards-terms.md`](../../docs/compliance/scryfall-and-wizards-terms.md)

## Goal

Turn the 4,865-line `app.py` monolith into a modular, layered package that is easy to extend, robust and secure. It must run locally now and be ready to host online later, with per-user data, and it must comply with the Scryfall API rules and the Wizards of the Coast Fan Content Policy at all times.

**Invariant for every ticket:** the HTTP-seam test suite stays green, URLs stay the same unless a ticket says otherwise, and docs are updated in the same change.

## Decisions

| # | Decision |
| :- | :--- |
| D1 | Docs are plain Markdown in the repo. No docs site. |
| D2 | Elasticsearch is removed. The database is the only search store. |
| D3 | Deployment targets: local and (later) online, as a website. |
| D4 | SQLAlchemy 2.0 (typed ORM, plain SQLAlchemy, not Flask-SQLAlchemy) + Alembic migrations. |
| D5 | uv is the only package manager. Pydantic validates data at every boundary. The dependency set in §Tooling is accepted. |
| D6 | No more merges from `pazhukov/magic_collector`. |
| D7 | Issues stay in the local `.scratch/` tracker. |
| D8 | ADRs 0002–0008 are written (ticket 06). |
| D9 | Multi-user: each user has their own collection, binders, decks and settings. Sharing comes later. |
| D10 | SQLite first, PostgreSQL later. New code avoids SQLite-only SQL. |
| D11 | Local only for now. Hosting platform is decided later (hosting is parked). |
| D12 | "App" means a website that works like an app on phones (responsive, installable PWA). |
| D13 | The names "Magic Collector" and the Kaldheim themes stay. Branding rules C12 apply. |
| D14 | Compliance with the Scryfall API rules and the Wizards Fan Content Policy is a hard requirement (C1–C14). |
| D15 | Sharing is not defined yet. Nothing is built for it. |
| D16 | The built-in tile gallery (card images in the repo) is replaced by picking a card through card search; its Scryfall art crop becomes the tile. Uploads stay. |
| D17 | The binder/deck header cover shows the card's art crop with an artist credit; uploaded images keep their look. |
| D18 | Prices refresh at most once per 24 h per card. There is no force-refresh. The UI shows when the next refresh is possible. |
| D19 | Python: minimum 3.13; CI tests 3.13 and 3.15. |
| D20 | Type checker: mypy. |
| D21 | Ownership: surface tickets (16–21) give repositories an `owner` argument that is ignored until ticket 29, which adds `owner_id` columns in one migration. |
| D22 | During the move, legacy `sqlite3` code gets its DB-API connection from the SQLAlchemy engine (one connection per request), so old and new code don't conflict. |

## Compliance requirements (binding, D14)

Full text, checks and sources: proposal §2.3 and the terms document.

| # | Requirement (short) | When |
| :- | :--- | :--- |
| C1 | All Scryfall calls go through one client module. | now |
| C2 | Accurate `User-Agent` (`MagicCollector/<version>`) and `Accept` header on every request. | now |
| C3 | Per-endpoint rate limits (500 ms search/named/random/collection, 6 s manifest, 100 ms others). | now |
| C4 | HTTP 429: wait ≥ 30 s, limited retries, then a clear error. | now |
| C5 | Cache ≥ 24 h; prices refreshed at most once per 24 h. | now |
| C6 | Large lookups use bulk data, not the API. | now |
| C7 | Exact Fan Content disclaimer + Scryfall/price notice in every page footer and README. | now |
| C8 | Card images unaltered (no crop of artist/copyright, no stretch/filter/watermark). | now |
| C9 | Art crops show the artist and © Wizards in the same view. | now |
| C10 | No Wizards card images or Scryfall data committed to the repo. | now |
| C11 | Card, set and search pages free and public; free accounts only for personal data. | online |
| C12 | Plain-text name; no Wizards/Scryfall logos or symbols as app branding; no implied endorsement. | now |
| C13 | No open card-data API or proxy; public JSON endpoints rate-limited. | online |
| C14 | No selling/licensing of the content; ads/donations only without blocking access. | online |

## Architecture

```
src/magic_collector/
  __init__.py      create_app(settings)
  config.py        pydantic-settings Settings
  db.py            engine, session per request, unit_of_work(), SQLite PRAGMAs
  models/          SQLAlchemy ORM models
  domain/          pure logic (no Flask/SQLAlchemy/requests)
  repositories/    all queries; owned data takes an owner argument
  schemas/         Pydantic: requests, responses, scryfall payloads
  services/        use cases; called by blueprints and CLI
  integrations/    scryfall.py (the only Scryfall client)
  storage/         uploads.py
  web/             blueprints/, errors, security, filters, context
  cli.py           magic-collector: db upgrade, load-bulk, backfill-a-prefix, create-user, serve
  templates/ static/
migrations/        Alembic (0001_baseline = today's schema)
tests/             web/, services/, domain/, migrations/, js/
```

Import rules: `domain` imports nothing from the app; `repositories` import `models`; `services` import `repositories`, `domain`, `integrations`, `schemas`; `web` and `cli` import `services` and `schemas` only. Details: proposal §3 and ADR 0002.

## Tooling

- **Runtime:** flask 3.1, sqlalchemy 2, alembic, pydantic 2, pydantic-settings, flask-wtf, flask-login, argon2-cffi, flask-limiter, requests 2.32+, pillow, waitress.
- **Removed:** elasticsearch, python-dotenv.
- **Dev group:** pytest, pytest-cov, ruff, mypy, types-requests, pip-audit, pre-commit.
- **Checks:** ruff (`E,F,I,B,UP,S,SIM`, `D` with the Google convention on domain/services; ticket 13 enabled it on domain/), mypy (strict on domain/services/schemas; ticket 32 sets the full strict checks), coverage floor, pre-commit with gitleaks, and GitHub Actions CI (`uv sync --locked`, Python 3.13 and 3.15, Node for JS tests, pip-audit, link check). Dependabot for uv and Actions.

## Docs

The user and developer documents are listed in proposal §4a. They are created as a skeleton in ticket 10, filled in by the ticket that changes the topic, and checked in ticket 30. The PR template has "docs updated" and "complies with C1–C14" checkboxes.

## Tickets and order

| Group | Tickets | Notes |
| :--- | :--- | :--- |
| Compliance fixes now (phase 0a) | 01 Scryfall helper · 02 24 h prices · 03 disclaimer/branding · 04 image integrity · 05 replace gallery images | Go first: the app breaks the Scryfall rules today. 05 needs 04. |
| Safety nets (phase 0) | 06 ADRs · 07 ruff/mypy/cov/pre-commit · 08 CI/Dependabot/PR template · 09 dependency upgrades · 10 housekeeping + doc skeleton | 07 after 01–05 (formatting commit). 08 after 07 and 09. |
| Foundation (phases 1–2a) | 11 src + factory + settings · 12 SQLAlchemy + Alembic baseline · 13 domain · 14 Scryfall module + bulk CLI · 15 remove Elasticsearch | 11 after 07 and 08. |
| Surfaces (phase 3) | 16 settings · 17 sets/cards · 18 collection/binders · 19 selection · 20 decks · 21 search | 16 is the pattern for the others. |
| Hardening (phases 4–5a) | 22 CSRF + POST-only · 23 uploads · 24 errors/headers/limits/server · 25 extract inline JS · 26 strict CSP · 27 mobile/PWA | 22–24 can start after 11. |
| Accounts (phase 6) | 28 users + login + single-user mode · 29 per-user ownership | After all surfaces are moved. |
| Wrap-up | 30 documentation pass | Last. |
| Owner decision | 31 card images in git history | `needs-info` |

Each ticket has a `Blocked by:` line. A ticket is ready to start when every ticket it lists is `done`.

| # | Ticket | Blocked by | Status |
| :- | :--- | :--- | :--- |
| [01](issues/01-scryfall-request-helper.md) | Shared Scryfall request helper: headers, rate limits, 429 back-off | None | done |
| [02](issues/02-price-refresh-24h.md) | Refresh prices at most once per 24 hours per card | 01 | done |
| [03](issues/03-fan-content-disclaimer.md) | Fan Content disclaimer, Scryfall credit and branding check | None | done |
| [04](issues/04-card-image-integrity.md) | Show card images unaltered and credit the artist for art crops | None | done |
| [05](issues/05-replace-gallery-card-images.md) | Remove committed card images and replace the tile gallery | 04 | done |
| [06](issues/06-write-adrs.md) | Write ADRs 0002–0008 | None | done |
| [07](issues/07-lint-format-types-precommit.md) | ruff, mypy, pytest-cov and pre-commit | 01, 02, 03, 04, 05 | done |
| [08](issues/08-ci-dependabot-pr-template.md) | GitHub Actions CI, Dependabot and PR template | 07, 09 | done |
| [09](issues/09-dependency-upgrades.md) | Upgrade Flask and requests; clean dependency audit | None | done |
| [10](issues/10-repo-housekeeping-doc-skeleton.md) | Repo housekeeping and documentation skeleton | None | done |
| [11](issues/11-src-layout-app-factory-settings.md) | src layout, app factory, Pydantic settings and logging | 07, 08 | done |
| [12](issues/12-sqlalchemy-session-alembic-baseline.md) | SQLAlchemy engine/session, unit of work and Alembic baseline | 11 | done |
| [13](issues/13-extract-domain-logic.md) | Move pure logic into `domain/` with unit tests | 11 | done |
| [14](issues/14-scryfall-integration-module.md) | Scryfall integration module, Pydantic payloads and bulk loader CLI | 01, 11, 13 | ready-for-agent |
| [15](issues/15-remove-elasticsearch.md) | Remove Elasticsearch | 11 | done |
| [16](issues/16-surface-settings.md) | Move settings (currency, theme, settings page, database stats) to the new layers | 12, 13 | ready-for-agent |
| [17](issues/17-surface-sets-cards.md) | Move sets, set cards and card detail to the new layers | 14, 16 | ready-for-agent |
| [18](issues/18-surface-collection-binders.md) | Move collection, binders and bulk add to the new layers | 17 | ready-for-agent |
| [19](issues/19-surface-selection.md) | Move selection mode endpoints to the new layers | 18 | ready-for-agent |
| [20](issues/20-surface-decks.md) | Move decks and the deck builder to the new layers | 18 | ready-for-agent |
| [21](issues/21-surface-search.md) | Move card search to the new layers | 15, 17 | ready-for-agent |
| [22](issues/22-csrf-and-post-only-mutations.md) | CSRF protection and no state changes over GET | 11 | ready-for-agent |
| [23](issues/23-safe-uploads.md) | Safe image uploads in a configurable upload folder | 11 | ready-for-agent |
| [24](issues/24-errors-headers-limits-server.md) | Error handling, security headers, cookies, pinned assets, rate limits and production server | 11 | ready-for-agent |
| [25](issues/25-extract-inline-js.md) | Move inline JavaScript from templates into static modules | 22 | ready-for-agent |
| [26](issues/26-strict-csp.md) | Strict Content-Security-Policy | 24, 25 | ready-for-agent |
| [27](issues/27-mobile-pwa.md) | Mobile layout and installable PWA | 25 | ready-for-agent |
| [28](issues/28-users-and-login.md) | User accounts, login and local single-user mode | 19, 20, 21, 22 | ready-for-agent |
| [29](issues/29-per-user-ownership.md) | Per-user collections, binders, decks and settings | 28 | ready-for-agent |
| [30](issues/30-documentation-pass.md) | Final documentation pass and changelog | 01–29, 32 (except 31) | ready-for-agent |
| [31](issues/31-card-images-git-history.md) | Decide on removing card images from the git history | 05 | needs-info |
| [32](issues/32-strict-type-checks.md) | Set the correct strict type checks | 13 | ready-for-agent |

## Parked (not in these tickets)

- **Hosting** (D11): platform choice, Dockerfile, reverse proxy/TLS, backups, health check, daily bulk price refresh for all users, GDPR basics. See proposal §5, phase 7.
- **PostgreSQL move** (D10): CI job against PostgreSQL, SQLite → PostgreSQL copy command.
- **Sharing** (D15, Q7).

## Open questions

- **Q3 Licence:** the repo has no licence, and the upstream code's rights are unclear. This must be settled before publishing or hosting.
- **Q7 Sharing:** not defined.
- **Q8 / ticket 31:** whether to remove the card images from the public git history.
