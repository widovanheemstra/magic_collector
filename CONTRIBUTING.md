# Contributing

How to propose and make changes to Magic Collector.

## Setup

See [docs/user/installation.md](docs/user/installation.md). Install the hooks with `uv run pre-commit install`.

## Before you open a pull request

- Tests pass: `uv run pytest`.
- The browser scripts type-check: `npm ci` once, then `npm run typecheck` (without `npm ci`, `uv run pytest` skips this check).
- Lint, format and types pass: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` and the strict run `uv run mypy --strict --follow-imports=silent src/magic_collector/domain src/magic_collector/schemas src/magic_collector/services src/magic_collector/storage`.
- A schema change has an Alembic revision.
- Docs are updated.
- The change complies with the Scryfall and Wizards rules C1–C14: [docs/dev/compliance.md](docs/dev/compliance.md).

## More

- [Architecture](docs/dev/architecture.md)
- [Adding a feature](docs/dev/adding-a-feature.md)
- [Testing](docs/dev/testing.md)
