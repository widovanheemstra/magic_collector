"""Parse request input into schemas and turn failures into the answer the caller expects."""

from typing import Any

from flask import flash, jsonify, request
from flask.typing import ResponseReturnValue
from pydantic import BaseModel, ValidationError

from magic_collector.schemas.requests import FieldError, field_errors
from magic_collector.schemas.responses import ErrorsResponse, MessageResponse
from magic_collector.services.errors import ServiceError
from magic_collector.services.tile_images import TileImageRefused


def json_body() -> dict[str, Any]:
    """The request's JSON object, or ``{}`` when the body is missing or not an object.

    An empty body then fails on the missing fields instead of crashing.
    """
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def parse_json[Model: BaseModel](model: type[Model]) -> Model:
    """Validate the JSON body into ``model``; raises ``ValidationError``."""
    return model.model_validate(json_body())


def json_errors(exc: ValidationError) -> ResponseReturnValue:
    """HTTP 400 with ``{"errors": [{field, message}, ...]}`` for a JSON route."""
    return jsonify(ErrorsResponse.from_validation(exc).model_dump()), 400


def service_failure(error: ServiceError) -> ResponseReturnValue:
    """``{"success": false, "message": ...}`` with the status the service chose."""
    return jsonify(MessageResponse(success=False, message=error.message).model_dump()), error.status


def flash_invalid(exc: ValidationError) -> None:
    """Flash one error message per invalid field, for an HTML route."""
    for error in field_errors(exc):
        flash(f"Invalid {error.field}: {error.message}", "error")


def json_tile_refused(error: TileImageRefused) -> ResponseReturnValue:
    """HTTP 400 with the refused tile URL as a field error, the shape of :func:`json_errors`."""
    errors = [FieldError(field=error.field, message=error.message)]
    message = f"Invalid {error.field}: {error.message}"
    return jsonify(ErrorsResponse(errors=errors, message=message).model_dump()), 400


def flash_tile_refused(error: TileImageRefused) -> None:
    """Flash the refused tile URL like a field error, as :func:`flash_invalid` does."""
    flash(f"Invalid {error.field}: {error.message}", "error")
