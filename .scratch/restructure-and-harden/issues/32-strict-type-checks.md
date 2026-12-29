# 32: Set the correct strict type checks

**What to build:** Make mypy's strict checks real on the pure layers. Ticket 13 could not use `strict = true` for `domain/`: mypy rejects it as a per-module setting (it leaked onto every module), so `pyproject.toml` lists a subset of the strict flags by hand. Replace that with a setup that applies the full `--strict` set to `domain/` and, as they land, `services/` and `schemas/`.

**Blocked by:** 13

**Status:** ready-for-agent

**Requirements:** Spec §Tooling (mypy strict on domain/services/schemas)

## Acceptance criteria

- [ ] `mypy --strict` passes on `src/magic_collector/domain/` with no hand-picked flag list standing in for it (for example a second `mypy --strict` run over those paths in pre-commit and CI, or per-module overrides that cover every strict flag mypy allows per module)
- [ ] The flags that cannot be set per module (`warn_redundant_casts`, `extra_checks`, `warn_unused_configs` and others) are covered by that setup
- [ ] The lenient baseline for the rest of `src/magic_collector` keeps passing
- [ ] Deck rows, `card_info`, collection rows and group results in `domain/` get `TypedDict` or dataclass types instead of `dict[str, Any]`; `Any` stays only where the data is truly open (parsed JSON)
- [ ] `services/` and `schemas/` join the strict set in the same change that adds them, or this ticket lists them
- [ ] `docs/dev/` (testing or architecture) and AGENTS.md describe how to run the strict check
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- Raised in the ticket 13 review: `domain/` passes today on a partial flag list, and most row types are `dict[str, Any]`, so "strict" passes cheaply.
