# Validation

How input is checked at the edges of the app (pydantic, forms).

## Request input

Every POST or JSON route parses its input into a model from `schemas/requests.py` with `Model.model_validate(...)`. Quantities and lists have upper bounds. A body that is not a JSON object parses as empty, so it fails on the missing fields instead of crashing. The shared helpers live in `web/validation.py`: `json_body()` and `parse_json(Model)` read the body, `json_errors(exc)` and `flash_invalid(exc)` answer a validation failure, and `service_failure(error)` answers a `ServiceError`. A refused tile URL (`services/tile_images.TileImageRefused`) is a field error the schema cannot see, because it needs the owner and the database: `json_tile_refused(error)` and `flash_tile_refused(error)` answer it in the same two shapes as a schema field error.

Search filters come from the query string through `SearchQuery.from_args(args, strict=...)`. The `/search` HTML page is lenient: a bad number, page or rarity is ignored, so an old or hand-edited link still shows results. The JSON route `/api/deck_advanced_search` uses `strict=True` and answers 400 with one field error per bad filter.

## Settings

`config.py` defines `Settings` (pydantic-settings). Values come from the environment and `.env` and are checked at startup: a bad value, `DEBUG=true` or `AUTH_MODE=local-single-user` on a non-loopback host, or a missing `SECRET_KEY` there stops the app with a clear message. Every field is listed in `docs/user/configuration.md` and `.env.example`; `tests/test_config.py` fails when one is missing.

## Scryfall data

Scryfall answers are parsed into the models in `schemas/scryfall.py` before anything is stored. A payload that does not fit raises a `ScryfallError` subclass (see [scryfall.md](scryfall.md)).

## Errors shown to users

- JSON routes: `web.validation.json_errors(exc)` answers HTTP 400 with `{"errors": [{field, message}], "success": false, "message": "..."}`.
- HTML routes: `web.validation.flash_invalid(exc)` flashes one message per field, then the route redirects.
- Form posts sent with `fetch` (for example `/update_deck`, posted as `FormData` by the deck builder) are JSON routes: they answer with `json_errors`, because the page script reads the answer and no redirect is followed.
- Failures of a valid request (for example "Binder not found") answer `{"success": false, "message": ...}` with the matching status.
