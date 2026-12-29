# Pydantic at the boundaries, uv as the only package manager

Bad input used to reach deep code and end as a 500 or an exception message in the response. We decided to **validate data with Pydantic wherever it enters or leaves the app**, and to use **uv as the only package manager**. Spec decision D5: [spec](../../.scratch/restructure-and-harden/spec.md).

## Decision

| Boundary | Use |
| :--- | :--- |
| Configuration | `pydantic-settings` `Settings`: typed, validated, the only code that reads the environment. |
| HTTP input | Each POST or JSON endpoint parses its body into a schema; bad input gives a 400/422 with field errors. |
| HTTP output | JSON responses are built from response schemas, so the contract is explicit. |
| Scryfall data | Payloads parse into schemas that allow extra fields, so a changed payload fails at the edge. |

`pyproject.toml` is the dependency list and `uv.lock` pins exact versions. `uv sync` installs, `uv run` runs; no `requirements.txt`, no `pip install`.

## Considered Options

- **Hand-written validation in routes.** Rejected: it is what produced scattered checks and 500s.
- **dataclasses or marshmallow.** Rejected: `pydantic-settings` is needed anyway, and one library at all boundaries is simpler.
- **pip with `requirements.txt`.** Rejected: no lock of transitive dependencies and no dependency groups.

## Consequences

- `domain` stays free of Pydantic and Flask; schemas live in `schemas/` and are separate from ORM models ([ADR 0003](0003-sqlalchemy-and-alembic.md)).
- Pre-commit runs `uv lock --check`; CI (ticket 08) will install with `uv sync --locked`.
