"""Move tile uploads from the old ``static/`` folders into the upload folder (ticket 23).

Before ticket 23, uploads were stored as ``static/group_images/<file>`` and
``static/deck_images/<file>`` and served as static files, SVG included. This
moves each file a binder or deck still points at: the image is checked and
re-encoded like a new upload and its URL updated. A file that is missing or
not an accepted image (an SVG, for example) is not moved; the tile then has no
image, and the file stays where it was so nothing is lost. Running it again
does nothing.
"""

from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from magic_collector.models import CollectionGroup, Deck
from magic_collector.repositories import tile_images
from magic_collector.storage import uploads

OLD_FOLDERS: dict[uploads.Kind, str] = {"binders": "group_images", "decks": "deck_images"}


@dataclass
class MoveReport:
    """What the move did."""

    moved: int = 0
    refused: list[str] = field(default_factory=list)


def _move_one(
    static_root: Path,
    upload_root: str,
    kind: uploads.Kind,
    row: CollectionGroup | Deck,
    report: MoveReport,
) -> None:
    old_url = row.image_url or ""
    relative = old_url[len("/static/") :]
    source = (static_root / relative).resolve()
    if static_root.resolve() not in source.parents or not source.is_file():
        report.refused.append(f"{old_url} (file not found)")
        row.image_url = None
        return
    try:
        with source.open("rb") as handle:
            image = uploads.prepare_image(handle)
    except uploads.UploadRejected as exc:
        report.refused.append(f"{old_url} ({exc})")
        row.image_url = None
        return
    row.image_url = uploads.save_image(upload_root, kind, row.id, image)
    report.moved += 1


def move_static_uploads(session: Session, static_root: str, upload_root: str) -> MoveReport:
    """Move every old ``/static/...`` upload a binder or deck uses; caller commits."""
    report = MoveReport()
    root = Path(static_root)
    for kind, folder in OLD_FOLDERS.items():
        prefix = f"/static/{folder}/"
        rows: list[CollectionGroup] | list[Deck] = (
            tile_images.binders_with_image_prefix(session, prefix)
            if kind == "binders"
            else tile_images.decks_with_image_prefix(session, prefix)
        )
        for row in rows:
            _move_one(root, upload_root, kind, row, report)
    return report
