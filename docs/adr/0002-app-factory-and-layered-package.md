# App factory and a layered package

The app was one 4,800-line module with routes, SQL and business rules mixed together, and it read the environment at import time. We decided to build it as a `src/magic_collector` package with an app factory, `create_app(settings)`, and to split the code into layers that depend on each other in one direction only: **domain → repositories → services → web / CLI**. Spec decisions D4, D5 and D22: [spec](../../.scratch/restructure-and-harden/spec.md).

## Import rules

- `domain` is pure. It imports nothing from the app: no Flask, no SQLAlchemy, no `requests`.
- `repositories` import `models` and run all queries.
- `services` are the use cases. They import `repositories`, `domain`, `integrations` and `schemas`.
- `web` (blueprints) and `cli` import `services` and `schemas` only. They never run SQL.
- `integrations` hold one module per external system (`scryfall.py` is the only Scryfall client).

## Considered Options

- **Keep the single module and add tests only.** Rejected: every change touches the same file, and nothing could be reused by the CLI or the bulk loader.
- **Flask blueprints without layers.** Rejected: blueprints alone move the SQL around but keep routes and rules coupled, so services and the CLI could not share code without a Flask app context.
- **A global `app` object configured by environment variables.** Rejected: tests had to set variables before import. The factory takes a typed `Settings` object, so a test builds its own app on a temporary database.

## Consequences

- The move is incremental. `legacy.py` keeps the old routes and SQL until the surface tickets (16–21) move them layer by layer; during the move it gets its DB-API connection from the SQLAlchemy engine (`db.get_raw_connection()`).
- The HTTP-seam test suite stays green at every step and URLs do not change.
- The import rules can be checked by a test or linter later; until then reviewers enforce them.
