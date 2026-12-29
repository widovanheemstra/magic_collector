"""Tile image uploads for binders and decks (hardened in ticket 23)."""

import os
import re
from typing import Any

from flask import current_app, url_for

ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "gif", "webp", "png", "svg"}
GROUP_UPLOAD_DIR = "group_images"
DECK_UPLOAD_DIR = "deck_images"


def slugify(text: str) -> str:
    """Lowercase, hyphenated slug for use in filenames."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return slug or "tile"


def save_tile_image(
    file_storage: Any, upload_dir_name: str, entity_id: int, name: str
) -> str | None:
    """Save an uploaded tile image under static/<upload_dir_name>.

    The filename is the entity's name slug plus its id (so a rename doesn't
    orphan the file and two entities with the same name can't collide).
    Returns the static URL, or None if the file extension isn't allowed.
    """
    filename = file_storage.filename
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return None

    upload_dir = os.path.join(current_app.static_folder or "", upload_dir_name)
    os.makedirs(upload_dir, exist_ok=True)

    slug = f"{slugify(name)}-{entity_id}"
    # Remove any previous upload for this entity under a different extension.
    for existing in os.listdir(upload_dir):
        if existing.rsplit(".", 1)[0] == slug:
            os.remove(os.path.join(upload_dir, existing))

    saved_name = f"{slug}.{ext}"
    file_storage.save(os.path.join(upload_dir, saved_name))
    return url_for("static", filename=f"{upload_dir_name}/{saved_name}")


def save_group_image(file_storage: Any, group_id: int, group_name: str) -> str | None:
    """Save a binder's uploaded tile image; returns its static URL or None."""
    return save_tile_image(file_storage, GROUP_UPLOAD_DIR, group_id, group_name)


def save_deck_image(file_storage: Any, deck_id: int, deck_name: str) -> str | None:
    """Save a deck's uploaded tile image; returns its static URL or None."""
    return save_tile_image(file_storage, DECK_UPLOAD_DIR, deck_id, deck_name)
