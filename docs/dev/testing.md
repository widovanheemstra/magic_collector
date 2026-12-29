# Testing

How to write and run tests. The pattern is in `AGENTS.md` (Testing).

## Seams

To be written.

## Fixtures

To be written.

## Coverage

To be written.

## Type checks

Two mypy runs, both in CI and pre-commit:

```bash
uv run mypy                       # lenient baseline over src/magic_collector
uv run mypy --strict --follow-imports=silent src/magic_collector/domain src/magic_collector/schemas src/magic_collector/services src/magic_collector/storage
```

`--strict` cannot be set per module in mypy (it would leak onto every module), so the pure layers get a second run with the full set, including the global flags (`warn_unused_configs`, `warn_redundant_casts`, `extra_checks`). `--follow-imports=silent` keeps errors in the lenient modules they import (web, repositories, `db.py`) out of that run.

