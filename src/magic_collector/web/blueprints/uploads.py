"""Serve uploaded tile images from the upload folder (outside the code tree)."""

from flask import Blueprint, abort, current_app, send_file
from flask.typing import ResponseReturnValue

from magic_collector.storage import uploads

bp = Blueprint("uploads", __name__)


@bp.route("/uploads/<kind>/<name>")
def uploaded_file(kind: str, name: str) -> ResponseReturnValue:
    """One stored upload, with a fixed image Content-Type and ``nosniff``."""
    found = uploads.stored_file(current_app.config["SETTINGS"].upload_path, f"{kind}/{name}")
    if found is None:
        abort(404)
    path, content_type = found
    response = send_file(path, mimetype=content_type, max_age=60 * 60 * 24 * 7)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
