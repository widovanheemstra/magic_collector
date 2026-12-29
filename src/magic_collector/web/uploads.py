"""Glue between a request's file field and ``storage/uploads.py``."""

from flask import current_app, request

from magic_collector.storage import uploads
from magic_collector.storage.uploads import Kind, PreparedImage, UploadRejected

__all__ = ["UploadRejected", "prepared_upload", "store"]


def prepared_upload(field: str = "image_file") -> PreparedImage | None:
    """The checked image of a file field, None when no file was sent.

    Raises :class:`UploadRejected` for a file that is not an accepted image.
    Call it before the first write, so a refused image saves nothing.
    """
    upload = request.files.get(field)
    if not upload or not upload.filename:
        return None
    return uploads.prepare_image(upload.stream)


def store(kind: Kind, entity_id: int, image: PreparedImage) -> str:
    """Write a prepared image for a binder or deck; returns its URL."""
    return uploads.save_image(current_app.config["SETTINGS"].upload_path, kind, entity_id, image)
