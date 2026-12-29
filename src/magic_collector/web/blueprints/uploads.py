"""Serve uploaded tile images from the upload folder (outside the code tree).

An upload is private: it is served only to the user whose binder or deck uses it.
"""

from flask import Blueprint, abort, current_app, send_file
from flask.typing import ResponseReturnValue

from magic_collector import db
from magic_collector.repositories import tile_images
from magic_collector.storage import uploads
from magic_collector.web.auth import current_owner_id

bp = Blueprint("uploads", __name__)


@bp.route("/uploads/<kind>/<name>")
def uploaded_file(kind: str, name: str) -> ResponseReturnValue:
    """One stored upload, with a fixed image Content-Type and ``nosniff``."""
    found = uploads.stored_file(current_app.config["SETTINGS"].upload_path, f"{kind}/{name}")
    if found is None:
        abort(404)
    if not tile_images.owner_uses_image(
        db.get_session(), f"/uploads/{kind}/{name}", current_owner_id()
    ):
        abort(404)  # someone else's upload: do not reveal that it exists
    path, content_type = found
    response = send_file(path, mimetype=content_type, max_age=60 * 60 * 24 * 7, conditional=True)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
