"""One place that answers every error: JSON for scripts, an HTML page for browsers.

No response ever carries exception text, a stack trace, SQL or a file path.
Unexpected exceptions are logged with their traceback and answered with a
fixed message. Rules: ``docs/dev/security.md``.
"""

import logging

from flask import Flask, Response, jsonify, make_response, render_template, request
from flask.typing import ResponseReturnValue
from markupsafe import escape
from werkzeug.exceptions import HTTPException

from magic_collector.integrations.scryfall import ScryfallError, ScryfallRateLimited
from magic_collector.schemas.responses import MessageResponse
from magic_collector.web.security import wants_json

logger = logging.getLogger(__name__)

# status -> (page title, message shown to the user)
MESSAGES: dict[int, tuple[str, str]] = {
    400: ("Bad request", "The request could not be understood."),
    404: ("Not found", "That page or item does not exist."),
    405: ("Method not allowed", "This address does not accept that kind of request."),
    413: ("Too large", "The upload is too large."),
    422: ("Invalid input", "Some of the input is not valid."),
    429: ("Too many requests", "Too many requests. Wait a moment and try again."),
    500: ("Something went wrong", "Something went wrong on our side. Please try again."),
    502: ("Scryfall unavailable", "Could not reach Scryfall. Try again later."),
}


def _message(status: int) -> tuple[str, str]:
    return MESSAGES.get(status, MESSAGES[500] if status >= 500 else MESSAGES[400])


def error_response(status: int, message: str | None = None) -> Response:
    """The error answer for ``status``: JSON when a script asked, else the error page."""
    title, default = _message(status)
    text = message or default
    if wants_json():
        response = jsonify(MessageResponse(success=False, message=text).model_dump())
    else:
        try:
            response = make_response(
                render_template("error.html", status=status, title=title, message=text)
            )
        except Exception:  # justified: the page itself may fail (database down); never recurse
            logger.exception("Could not render the error page")
            response = make_response(
                f"<!doctype html><title>{escape(title)}</title><p>{escape(text)}</p>"
            )
    response.status_code = status
    return response


def _http_error(error: HTTPException) -> ResponseReturnValue:
    status = error.code or 500
    if status >= 500:
        logger.error("HTTP %s on %s", status, request.path)
    response = error_response(status)
    allow = error.get_response().headers.get("Allow")
    if allow:
        response.headers["Allow"] = allow
    return response


def _unexpected(error: Exception) -> ResponseReturnValue:
    logger.error("Unhandled error on %s %s", request.method, request.path, exc_info=error)
    return error_response(500)


def _scryfall_rate_limited(error: ScryfallRateLimited) -> ResponseReturnValue:
    return error_response(429, "Scryfall is rate limiting us. Wait a few minutes and try again.")


def _scryfall_error(error: ScryfallError) -> ResponseReturnValue:
    logger.warning("Scryfall request failed: %s", error)
    return error_response(502)


def init_app(app: Flask) -> None:
    """Register the handlers. Specific exceptions first; anything else is a 500."""
    app.register_error_handler(ScryfallRateLimited, _scryfall_rate_limited)
    app.register_error_handler(ScryfallError, _scryfall_error)
    app.register_error_handler(HTTPException, _http_error)
    app.register_error_handler(Exception, _unexpected)
