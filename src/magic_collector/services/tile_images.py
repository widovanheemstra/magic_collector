"""Tile image rules: an upload URL is private to its owner, and a file goes when no row uses it.

A tile URL that points at an upload (``/uploads/...``) is accepted only when a
binder or deck of the same owner already uses exactly that URL, so another
user's upload cannot be claimed by pasting its URL. Services that drop an
upload URL from a row pass it through :func:`released_uploads`; the blueprint
deletes the released files after the commit (``web/uploads.discard``).
"""

from collections.abc import Iterable

from sqlalchemy.orm import Session

from magic_collector.repositories import tile_images as repo
from magic_collector.services.errors import ServiceError
from magic_collector.storage.uploads import is_upload_url

REFUSED_MESSAGE = (
    "must be a Scryfall card image (https://cards.scryfall.io/...) or an image you "
    "uploaded: pick a card or upload an image instead"
)


class TileImageRefused(ServiceError):
    """A tile URL that points at an upload the owner does not use.

    The message is the same whether the file exists or not, and never names it.
    """

    field = "image_url"

    def __init__(self) -> None:
        super().__init__(REFUSED_MESSAGE)


def check_tile_url(session: Session, url: str | None, *, owner: int | None) -> None:
    """Raise :class:`TileImageRefused` for an upload URL none of the owner's tiles uses.

    Other URLs (Scryfall images, empty) are not checked here; the request
    schema already limits them. The match is exact: the upload route rebuilds
    the URL from the decoded path, so an encoded variant matches no file.
    """
    if is_upload_url(url) and not repo.owner_uses_image(session, str(url), owner):
        raise TileImageRefused


def released_by_replacing(session: Session, old_url: str | None, new_url: str | None) -> list[str]:
    """The upload URLs released by replacing ``old_url`` with ``new_url`` (none when unchanged)."""
    return released_uploads(session, [old_url] if old_url != new_url else [])


def released_uploads(session: Session, urls: Iterable[str | None]) -> list[str]:
    """The upload URLs from ``urls`` that no binder or deck of any user uses any more.

    Flushes first, so the caller's pending changes count.
    """
    session.flush()
    released: list[str] = []
    for url in urls:
        if (
            url
            and is_upload_url(url)
            and url not in released
            and not repo.image_in_use(session, url)
        ):
            released.append(url)
    return released
