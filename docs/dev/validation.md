# Validation

How input is checked at the edges of the app (pydantic, forms).

## Request input

Every POST or JSON route parses its input into a model from `schemas/requests.py` with `Model.model_validate(...)`. Quantities and lists have upper bounds. A body that is not a JSON object parses as empty, so it fails on the missing fields instead of crashing. The shared helpers live in `web/validation.py`: `json_body()` and `parse_json(Model)` read the body, `json_errors(exc)` and `flash_invalid(exc)` answer a validation failure, and `service_failure(error)` answers a `ServiceError`.

Search filters come from the query string through `SearchQuery.from_args(args, strict=...)`. The `/search` HTML page is lenient: a bad number, page or rarity is ignored, so an old or hand-edited link still shows results. The JSON route `/api/deck_advanced_search` uses `strict=True` and answers 400 with one field error per bad filter.

## Settings

To be written.

## Errors shown to users

- JSON routes: `web.validation.json_errors(exc)` answers HTTP 400 with `{"errors": [{field, message}], "success": false, "message": "..."}`.
- HTML routes: `web.validation.flash_invalid(exc)` flashes one message per field, then the route redirects.
- Form posts sent with `fetch` (for example `/update_deck`, posted as `FormData` by the deck builder) are JSON routes: they answer with `json_errors`, because the page script reads the answer and no redirect is followed.
- Failures of a valid request (for example "Binder not found") answer `{"success": false, "message": ...}` with the matching status.
