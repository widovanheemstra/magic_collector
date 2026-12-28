# 11: src layout, app factory, Pydantic settings and logging

**What to build:** Create the `src/magic_collector/` package with `create_app(settings=None)`, a `pydantic-settings` `Settings` class and logging. `app.py` becomes a thin shim that builds the app from the factory and re-exports what tests and scripts still import, so behaviour and URLs do not change.

**Blocked by:** 07, 08

**Status:** ready-for-agent

**Requirements:** Spec §Architecture; D5; S7

## Acceptance criteria

- [ ] `src/` layout with `[project.scripts] magic-collector = "magic_collector.cli:main"`; `uv run magic-collector --help` works; `uv run app.py` still works
- [ ] `Settings` (pydantic-settings) reads env/`.env`: `database_url` (default `sqlite:///magic_collector.db`, still honours `DATABASE`), `secret_key`, `debug` (default False), `host`, `port`, `scryfall_user_agent` if kept; invalid values fail at startup with a clear message; `python-dotenv` removed
- [ ] Startup refuses `debug=True` when `host` is not a loopback address
- [ ] `create_app(settings)` registers the existing routes, filters and context processors; templates and static folders move into the package
- [ ] `print()` replaced by `logging` with a configured format and level
- [ ] `tests/conftest.py` builds the app via `create_app(Settings(...))` with a temp database; the "set env before import" trick and its comment are removed
- [ ] `docs/dev/architecture.md` (first version) and `docs/user/configuration.md` (all settings) written; `.env.example` matches `Settings`; a test checks every `Settings` field appears in both
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

