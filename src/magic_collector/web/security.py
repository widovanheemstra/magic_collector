"""Request security: the secret key, CSRF protection and the CSRF failure answer.

Rules for changes are in ``docs/dev/security.md``.
"""

import logging
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, render_template, request
from flask.typing import ResponseReturnValue
from flask_wtf.csrf import CSRFError, CSRFProtect

from magic_collector.config import Settings
from magic_collector.schemas.responses import MessageResponse

logger = logging.getLogger(__name__)

csrf = CSRFProtect()

SECRET_KEY_FILE = "secret_key"  # noqa: S105 (a file name, not a secret)


class MissingSecretKey(RuntimeError):
    """``SECRET_KEY`` is not set and the app does not run locally."""


def resolve_secret_key(settings: Settings) -> str:
    """The configured secret key, or (locally) one generated once and kept in the instance folder.

    The generated key is stored in ``<instance_dir>/secret_key`` with mode 600,
    so sessions survive a restart. Outside local mode a missing key stops startup.
    """
    if settings.secret_key:
        return settings.secret_key
    if not settings.is_local:
        raise MissingSecretKey(
            f"SECRET_KEY must be set when the app listens on {settings.host!r} "
            "(not a loopback address)."
        )
    path = Path(settings.instance_dir) / SECRET_KEY_FILE
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_hex(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(key)
    os.chmod(path, 0o600)
    logger.info("Generated a secret key in %s", path)
    return key


def safe_referrer(fallback: str) -> str:
    """The referring page when it is on this site (path and query only), else ``fallback``.

    Redirecting to a raw ``Referer`` header would be an open redirect.
    """
    referrer = request.referrer
    if not referrer:
        return fallback
    parts = urlsplit(referrer)
    if parts.netloc and parts.netloc != request.host:
        return fallback
    if parts.scheme not in ("", "http", "https") or not parts.path.startswith("/"):
        return fallback
    if parts.path.startswith("//"):
        return fallback
    return parts.path + (f"?{parts.query}" if parts.query else "")


def wants_json() -> bool:
    """True when the caller is a script (``fetch``) rather than a page load or a form post.

    Browsers name ``text/html`` in ``Accept`` for page loads and form posts;
    ``fetch`` sends ``*/*``. Without either hint a GET is a page and anything
    else is a script.
    """
    if request.is_json or request.path.startswith("/api/"):
        return True
    accept = request.headers.get("Accept", "")
    if "text/html" in accept:
        return False
    if "application/json" in accept or "*/*" in accept:
        return True
    return request.method != "GET"


def _csrf_failed(error: CSRFError) -> ResponseReturnValue:
    logger.warning(
        "CSRF check failed on %s %s: %s", request.method, request.path, error.description
    )
    message = "The form expired or was sent from another site. Reload the page and try again."
    if wants_json():
        return jsonify(MessageResponse(success=False, message=message).model_dump()), 400
    return render_template("error.html", status=400, title="Bad request", message=message), 400


def init_app(app: Flask, settings: Settings) -> None:
    """Set the secret key and enable CSRF protection on every state-changing request."""
    app.secret_key = resolve_secret_key(settings)
    # The token lives as long as the session: a page left open for hours still saves.
    app.config["WTF_CSRF_TIME_LIMIT"] = None
    csrf.init_app(app)
    app.register_error_handler(CSRFError, _csrf_failed)
