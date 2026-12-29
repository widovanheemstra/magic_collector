# Adding a feature

The steps to add a page or an action, from test to docs. The worked example is the settings surface (ticket 16): display currency, theme, the settings page and the database counts. Copy its shape. The catalog and collection surfaces (tickets 17-18) show the same shape at a larger size: a service that never commits, a blueprint that wraps writes in `db.unit_of_work()`, and request schemas that answer 400 with `{"errors": [...]}`.

## Write the test first

Start with a test through the Flask test client (`tests/web/test_settings.py`). Assert only what a user or caller sees: status code, redirect target, rendered HTML, JSON body, and the database row afterwards. Then add service tests in `tests/services/` for the rules, and a unit test in `tests/domain/` for any pure function. See [testing.md](testing.md).

## Layers

A request crosses the layers in one direction. Each layer imports only the ones on its right.

```
web/blueprints  ->  services  ->  repositories  ->  models
      |                |
   schemas          domain (pure rules)
```

| Layer | Settings example | Rule |
|---|---|---|
| `models/` | `Setting` (maps `schema.settings`) | ORM classes. One table definition: they map the Alembic metadata in `schema.py`. |
| `repositories/` | `settings.get_value`, `set_value`, `database_counts` | All queries. Take a `Session`. Owned data takes a required `owner` argument and every query filters on it (`repositories/ownership.py`; see [database.md](database.md)). No SQLite-only SQL: use the portable `select`, `session.get`, `func`. |
| `services/` | `preferences`, `database_stats` | Use cases. Take a `Session`, return plain values or schema objects, commit when they write. Never import Flask. |
| `schemas/` | `requests.CurrencyChoice`, `responses.DatabaseStatsResponse` | Pydantic. Requests parse input. Responses build JSON. |
| `web/blueprints/` | `settings.py` | Parse the request, call a service, build the response. No SQL. |

## Requests and responses

1. Parse every input into a model from `schemas/requests.py`, with `Model.model_validate({...})`. Never read raw values past the blueprint.
2. On `ValidationError`, use `field_errors(exc)`. HTML routes `flash(..., "error")` and redirect (the base template shows the message); JSON routes call `web.validation.json_errors(exc)`, which answers HTTP 400 with `ErrorsResponse.from_validation(exc)`: the `errors` list plus `success: false` and a `message`, so page scripts that read those keys keep working.
3. Build JSON from `schemas/responses.py` (`DatabaseStatsResponse(...).model_dump()`), not from a hand-written dict.
4. Keep URLs unchanged. Register the blueprint in `create_app` and use `url_for('<blueprint>.<endpoint>')` in templates.

`mypy --strict` runs over `domain/`, `schemas/`, `services/` and `storage/` (a second run next to the lenient baseline; see `pyproject.toml` and `docs/dev/testing.md`). A new module in those folders is strict at once; nothing to register. Row shapes passed between services and `domain/` are `TypedDict`s (`domain/views.py`, `domain/deck_rules.py`).

## Schema changes

Change `schema.py`, then add an Alembic revision (`uv run alembic revision --autogenerate -m "..."`) and review it. A test fails if the two differ. See [database.md](database.md).

## Docs and compliance

Update the doc for the topic you changed, and list new modules in [architecture.md](architecture.md). Check the change against [compliance.md](compliance.md): Scryfall calls only through `integrations/scryfall.py`, the 24 h price rule, and the footer disclaimer.
