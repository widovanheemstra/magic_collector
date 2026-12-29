"""Pydantic models for the Scryfall payloads the app reads.

Scryfall adds fields over time, so every model allows extra fields
(``extra="allow"``) and only requires the few the app cannot work without.
Use :meth:`ScryfallCard.as_record` to get the payload back as the plain dict
that :func:`magic_collector.services.catalog_sync.upsert_card` stores. It keeps
only the fields Scryfall sent, so "missing" and "null" stay different.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict


class _Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    def as_record(self) -> dict[str, Any]:
        """The payload as a plain dict, without fields Scryfall did not send."""
        return self.model_dump(exclude_unset=True)


class ScryfallSet(_Payload):
    """A set from ``GET /sets``."""

    id: str
    code: str
    name: str
    set_type: str | None = None
    released_at: str | None = None
    block_code: str | None = None
    block: str | None = None
    parent_set_code: str | None = None
    card_count: int | None = None
    digital: bool | None = None
    foil_only: bool | None = None
    nonfoil_only: bool | None = None
    scryfall_uri: str | None = None
    uri: str | None = None
    icon_svg_uri: str | None = None
    search_uri: str | None = None
    printed_size: int | None = None


class ScryfallCardFace(_Payload):
    """One face of a double-faced card."""

    name: str | None = None
    mana_cost: str | None = None
    type_line: str | None = None
    oracle_text: str | None = None
    artist: str | None = None
    image_uris: dict[str, str] | None = None


class ScryfallCard(_Payload):
    """A card object (``card_faces`` is set on double-faced cards)."""

    id: str
    name: str
    set: str | None = None
    set_name: str | None = None
    collector_number: str | None = None
    rarity: str | None = None
    mana_cost: str | None = None
    type_line: str | None = None
    oracle_text: str | None = None
    cmc: float | None = None
    colors: list[str] | None = None
    color_identity: list[str] | None = None
    keywords: list[str] | None = None
    legalities: dict[str, str] | None = None
    prices: dict[str, str | None] | None = None
    image_uris: dict[str, str] | None = None
    card_faces: list[ScryfallCardFace] | None = None


class ScryfallList(_Payload):
    """One page of a Scryfall list object (``/sets``, ``/cards/search``)."""

    data: list[dict[str, Any]]
    has_more: bool = False
    next_page: str | None = None


class ScryfallCollectionResult(_Payload):
    """Answer of ``POST /cards/collection``."""

    data: list[ScryfallCard] = []
    not_found: list[dict[str, Any]] = []


class BulkDataInfo(_Payload):
    """One entry of the bulk data list."""

    type: str
    download_uri: str
    updated_at: str | None = None
    size: int | None = None
    content_type: str | None = None


class BulkDataList(_Payload):
    """Answer of ``GET /bulk-data``."""

    data: list[BulkDataInfo]
