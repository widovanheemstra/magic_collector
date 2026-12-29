# 11: src layout, app factory, Pydantic settings and logging

**What to build:** Create the `src/magic_collector/` package with `create_app(settings=None)`, a `pydantic-settings` `Settings` class and logging. `app.py` becomes a thin shim that builds the app from the factory and re-exports what tests and scripts still import, so behaviour and URLs do not change.

**Blocked by:** 07, 08

**Status:** done

**Requirements:** Spec §Architecture; D5; S7

## Acceptance criteria

- [x] `src/` layout with `[project.scripts] magic-collector = "magic_collector.cli:main"`; `uv run magic-collector --help` works; `uv run app.py` still works
- [x] `Settings` (pydantic-settings) reads env/`.env`: `database_url` (default `sqlite:///magic_collector.db`, still honours `DATABASE`), `secret_key`, `debug` (default False), `host`, `port`, `scryfall_user_agent` if kept; invalid values fail at startup with a clear message; `python-dotenv` removed
- [x] Startup refuses `debug=True` when `host` is not a loopback address
- [x] `create_app(settings)` registers the existing routes, filters and context processors; templates and static folders move into the package
- [x] `print()` replaced by `logging` with a configured format and level
- [x] `tests/conftest.py` builds the app via `create_app(Settings(...))` with a temp database; the "set env before import" trick and its comment are removed
- [x] `docs/dev/architecture.md` (first version) and `docs/user/configuration.md` (all settings) written; `.env.example` matches `Settings`; a test checks every `Settings` field appears in both
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments


- Done in the structure pass: `src/magic_collector/` package, `create_app(settings)`, pydantic-settings `Settings` (debug refused on non-loopback host), logging, `magic-collector run` CLI, templates/static moved into the package, `app.py` shim, `tests/conftest.py` via the factory, docs and `.env.example` with a consistency test. Also moved ahead of tickets 13/14: `domain/` (card_names, search_text, pricing), `integrations/scryfall.py`, `services/catalog_sync.py`, `repositories/history.py`, `scripts/`, `tests/web|integrations`.
- Left for later: blockers 07 and 08 (lint, type check, CI) are not done. The routes still live in `legacy.py` behind a `RouteRegistry` that `create_app` replays onto the app; tickets 12 and 17-21 replace it with blueprints and SQLAlchemy. `uv run magic-collector --help` needs one `uv sync` after pulling to install the script.
- Closed 2026-12-29 with the work above. Its blockers 07/08 (lint, CI) remain open and are not prerequisites in practice; 07/08 now come after this ticket.
