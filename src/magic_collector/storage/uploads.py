"""Tile image uploads: the only code that reads, checks and stores an uploaded file.

An upload is decoded with Pillow, so a file whose content is not a JPEG, PNG,
WebP or GIF image is refused whatever its extension says (SVG is never
accepted: it can carry script). The image is re-encoded, which drops EXIF and
other metadata, and stored under ``Settings.upload_path`` with a generated
name, outside the code tree. ``/uploads/<kind>/<name>`` serves it
(``web/blueprints/uploads.py``).
"""

import io
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal

from PIL import Image, ImageSequence, UnidentifiedImageError

Kind = Literal["binders", "decks"]
KINDS: tuple[Kind, ...] = ("binders", "decks")

URL_PREFIX = "/uploads/"
# Pillow format name -> (file extension, Content-Type to serve it with).
FORMATS: dict[str, tuple[str, str]] = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
    "GIF": ("gif", "image/gif"),
}
CONTENT_TYPES = {ext: mime for ext, mime in FORMATS.values()}
MAX_SIDE = 4096
MAX_PIXELS = MAX_SIDE * MAX_SIDE
MAX_FRAMES = 200
STORED_NAME = re.compile(
    r"^(binders|decks)/(binder|deck)-(\d+)-([0-9a-f]{16})\.(jpg|png|webp|gif)$"
)


class UploadRejected(ValueError):
    """The upload is not an image the app accepts; ``str(error)`` is safe to show."""


@dataclass(frozen=True)
class PreparedImage:
    """A checked, re-encoded image ready to store."""

    data: bytes
    extension: str


def _open(stream: IO[bytes]) -> Image.Image:
    try:
        # Only the accepted formats' decoders may run: any other file (TIFF,
        # BMP, ...) is refused before Pillow parses it.
        probe = Image.open(stream, formats=list(FORMATS))
        probe.verify()  # structure check; the image cannot be used after this
        stream.seek(0)
        return Image.open(stream, formats=list(FORMATS))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise UploadRejected("The file is not a JPEG, PNG, WebP or GIF image.") from exc


def prepare_image(stream: IO[bytes]) -> PreparedImage:
    """Check an uploaded file and re-encode it; raises :class:`UploadRejected`.

    The content decides, not the file name: the format must be JPEG, PNG, WebP
    or GIF and each side at most 4096 pixels. Re-encoding drops metadata.
    """
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS  # larger is refused as a decompression bomb
    image = _open(stream)
    fmt = image.format or ""
    if fmt not in FORMATS:
        raise UploadRejected("Only JPEG, PNG, WebP and GIF images are accepted.")
    width, height = image.size
    if width > MAX_SIDE or height > MAX_SIDE:
        raise UploadRejected(f"The image is too large: at most {MAX_SIDE} x {MAX_SIDE} pixels.")
    extension = FORMATS[fmt][0]
    frames = getattr(image, "n_frames", 1)
    if frames > MAX_FRAMES:
        raise UploadRejected(f"The animation has too many frames (at most {MAX_FRAMES}).")
    out = io.BytesIO()
    try:
        if fmt == "JPEG":
            image.convert("RGB").save(out, "JPEG", quality=90)
        elif fmt == "PNG":
            image.save(out, "PNG", optimize=True)
        elif frames > 1:  # animated GIF or WebP: keep the animation
            sequence = [frame.copy() for frame in ImageSequence.Iterator(image)]
            sequence[0].save(
                out,
                fmt,
                save_all=True,
                append_images=sequence[1:],
                loop=image.info.get("loop", 0),
                duration=image.info.get("duration", 100),
            )
        else:
            image.save(out, fmt)
    except (OSError, ValueError) as exc:
        raise UploadRejected("The image could not be read.") from exc
    return PreparedImage(data=out.getvalue(), extension=extension)


def _prefix(kind: Kind, entity_id: int) -> str:
    return f"{kind[:-1]}-{entity_id}-"


def save_image(root: str, kind: Kind, entity_id: int, image: PreparedImage) -> str:
    """Store ``image`` for a binder or deck and return its URL (``/uploads/...``).

    Earlier uploads of the same binder or deck are removed. The name is
    generated, never taken from the upload, so a browser cache never shows the
    old image.
    """
    folder = Path(root) / kind
    folder.mkdir(parents=True, exist_ok=True)
    prefix = _prefix(kind, entity_id)
    name = f"{prefix}{secrets.token_hex(8)}.{image.extension}"
    (folder / name).write_bytes(image.data)
    for old in folder.iterdir():
        if old.name.startswith(prefix) and old.name != name:
            old.unlink(missing_ok=True)
    return f"{URL_PREFIX}{kind}/{name}"


def stored_file(root: str, relative: str) -> tuple[Path, str] | None:
    """The file and Content-Type of a stored upload, or None when the name is not one of ours."""
    match = STORED_NAME.match(relative)
    if not match:
        return None
    path = Path(root) / relative
    return (path, CONTENT_TYPES[match.group(5)]) if path.is_file() else None


def is_upload_url(url: str | None) -> bool:
    """True when ``url`` points at a stored upload."""
    return bool(url) and str(url).startswith(URL_PREFIX)


def delete_image(root: str, url: str | None) -> None:
    """Remove the stored file behind an upload URL (no error when it is gone)."""
    if not url or not is_upload_url(url):
        return
    found = stored_file(root, url[len(URL_PREFIX) :])
    if found:
        os.remove(found[0])
