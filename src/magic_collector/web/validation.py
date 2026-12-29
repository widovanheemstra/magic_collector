"""Turn a failed input parse into the answer the caller expects."""

from flask import flash, jsonify
from flask.typing import ResponseReturnValue
from pydantic import ValidationError

from magic_collector.schemas.requests import field_errors
from magic_collector.schemas.responses import ErrorsResponse


def json_errors(exc: ValidationError) -> ResponseReturnValue:
    """HTTP 400 with ``{"errors": [{field, message}, ...]}`` for a JSON route."""
    return jsonify(ErrorsResponse.from_validation(exc).model_dump()), 400


def flash_invalid(exc: ValidationError) -> None:
    """Flash one error message per invalid field, for an HTML route."""
    for error in field_errors(exc):
        flash(f"Invalid {error.field}: {error.message}", "error")
