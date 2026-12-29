# Validation

How input is checked at the edges of the app (pydantic, forms).

## Request input

Every POST or JSON route parses its input into a model from `schemas/requests.py` with `Model.model_validate(...)`. Quantities and lists have upper bounds. A body that is not a JSON object parses as empty, so it fails on the missing fields instead of crashing.

## Settings

To be written.

## Errors shown to users

- JSON routes: `web.validation.json_errors(exc)` answers HTTP 400 with `{"errors": [{field, message}], "success": false, "message": "..."}`.
- HTML routes: `web.validation.flash_invalid(exc)` flashes one message per field, then the route redirects.
- Failures of a valid request (for example "Binder not found") answer `{"success": false, "message": ...}` with the matching status.
