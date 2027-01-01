"""Response schemas: JSON bodies are built from these, never from ad-hoc dicts."""

from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from magic_collector.domain.deck_rules import OwnStatus
from magic_collector.schemas.requests import FieldError, field_errors


class DatabaseStats(BaseModel):
    """Row counts shown on the settings page."""

    model_config = ConfigDict(frozen=True)

    total_cards: int
    total_sets: int
    collection_cards: int
    total_decks: int


class DatabaseStatsResponse(BaseModel):
    """``GET /get_database_stats`` on success."""

    success: bool = True
    stats: DatabaseStats


class MessageResponse(BaseModel):
    """The ``{success, message}`` shape most JSON endpoints answer with."""

    success: bool
    message: str


class ErrorsResponse(BaseModel):
    """Answer to invalid JSON input (HTTP 400).

    ``success`` and ``message`` repeat the errors in the shape the page scripts
    already read from every failed call.
    """

    errors: list[FieldError]
    success: bool = False
    message: str = ""

    @classmethod
    def from_validation(cls, exc: ValidationError) -> "ErrorsResponse":
        """Build the answer for a request that failed validation."""
        errors = field_errors(exc)
        message = "; ".join(f"Invalid {e.field}: {e.message}" for e in errors)
        return cls(errors=errors, message=message)


# --- Catalog -------------------------------------------------------------------------


class NamesResponse(BaseModel):
    """``GET /api/card_names``: autocomplete names."""

    names: list[str]


class AddedResponse(BaseModel):
    """A write that added things: how many, and a message to show."""

    success: bool = True
    added: int
    message: str
    already_present: int | None = None


class CardPayload(BaseModel):
    """The card detail ``GET /api/card_by_name`` returns."""

    id: str
    name: str | None
    mana_cost: str | None
    cmc: float | None
    type_line: str | None
    oracle_text: str | None
    power: str | None
    toughness: str | None
    set_code: str | None
    set_name: str | None
    collector_number: str | None
    rarity: str | None
    artist: str | None
    legalities: dict[str, Any] | None
    prices: dict[str, Any] | None
    image_uris: dict[str, Any] | None
    card_faces: list[dict[str, Any]] | None


class CardByNameResponse(BaseModel):
    """``GET /api/card_by_name`` on success."""

    success: bool = True
    card: CardPayload


# --- Collection ----------------------------------------------------------------------


class QuantityResponse(BaseModel):
    """Pool quantities of a card after a change."""

    success: bool = True
    message: str
    non_foil_qty: int
    foil_qty: int
    new_quantity: int | None = None


class ResolvedLine(BaseModel):
    """One bulk-add line, resolved to a stored printing or reported as not found."""

    ok: bool
    line: str
    quantity: int
    is_foil: bool
    card_id: str | None = None
    name: str | None = None
    set_code: str | None = None
    note: str | None = None
    message: str | None = None
    name_part: str | None = None


class ResolveCardsResponse(BaseModel):
    """``POST /api/resolve_cards``: the preview list."""

    success: bool = True
    rows: list[ResolvedLine]
    total: int


class PriceRefreshError(BaseModel):
    """One card the price refresh could not update."""

    card: str
    reason: str


class PriceProgressEvent(BaseModel):
    """NDJSON ``progress`` line of ``POST /update_collection_prices``."""

    type: str = "progress"
    updated: int
    errors: int
    total: int


class PriceErrorEvent(BaseModel):
    """NDJSON ``error`` line: the cards of one batch that failed."""

    type: str = "error"
    errors: list[PriceRefreshError]


class PriceDoneEvent(BaseModel):
    """Final NDJSON ``done`` line of the price refresh."""

    type: str = "done"
    success: bool
    total: int
    updated: int
    errors: int
    skipped: int
    error_details: list[PriceRefreshError]
    message: str


# --- Search --------------------------------------------------------------------------


class PickerResult(BaseModel):
    """One card in the deck builder add panel and the tile card picker."""

    name: str | None
    mana_cost: str
    type_line: str
    own: int
    price: float | None
    image: str | None
    art_crop: str | None


class CardPickerResponse(BaseModel):
    """``GET /api/card_search``."""

    results: list[PickerResult]


class DeckSearchResult(BaseModel):
    """One card in the deck builder's advanced-search panel."""

    id: str
    name: str
    mana_cost: str
    type_line: str
    oracle_text: str
    abilities: list[str]
    own: int
    price: float | None
    image: str | None


class DeckSearchResponse(BaseModel):
    """``GET /api/deck_advanced_search``."""

    results: list[DeckSearchResult]
    total_results: int
    engine: str


# --- Selection mode ----------------------------------------------------------------------------


class NamedId(BaseModel):
    """An id with a display name (a binder or a deck in a picker)."""

    id: int
    name: str


class SelectionOptionsResponse(BaseModel):
    """``GET /api/selection/options``."""

    success: bool = True
    binders: list[NamedId]
    decks: list[NamedId]


class PreviewItem(BaseModel):
    """Before and after quantity of one selected card."""

    card_id: str
    name: str | None
    before: int
    after: int


class PreviewResponse(BaseModel):
    """``POST /api/selection/collection/preview``."""

    success: bool = True
    count: int
    items: list[PreviewItem]


class DeletedResponse(BaseModel):
    """What a batch delete removed."""

    success: bool = True
    message: str
    deleted: int


class SelectionResultResponse(BaseModel):
    """What a selection action changed. Unused counts are left out of the JSON."""

    success: bool = True
    message: str
    added: int | None = None
    removed: int | None = None
    binder_id: int | None = None
    deck_id: int | None = None


# --- Decks ------------------------------------------------------------------------------------------


# --- The deck builder view (ADR 0009) ---------------------------------------------------------


class DeckBuilderRow(BaseModel):
    """One card row of the builder view: a card name in one zone."""

    name: str
    quantity: int
    mana_cost: str
    type_line: str
    price: float | None
    line_value: float
    own: int
    """Copies of this name in the collection (both zones share them)."""
    status: OwnStatus
    """``domain/deck_rules.deck_ownership``: owned when the collection holds every copy
    of the name in the deck, across both zones; not_found when the catalog lacks it."""
    image: str | None
    """The whole card's image (never an art crop), shown in the preview while the row is
    hovered; None keeps the deck's preview."""
    is_commander: bool = False
    """A main-deck row the owner marked as a commander (kept in any format)."""


class DeckBuilderGroup(BaseModel):
    """One titled group of a zone's rows, by the names of its rows (in order)."""

    title: str
    names: list[str]


class DeckBuilderZoneGroups(BaseModel):
    """The groups of both zones for one group mode."""

    main: list[DeckBuilderGroup]
    sideboard: list[DeckBuilderGroup]


class DeckBuilderCurveBar(BaseModel):
    """One bar of the mana curve (main deck copies by mana value)."""

    label: str
    count: int
    pct: int


class DeckBuilderOwnership(BaseModel):
    """The ownership block: copies owned of all copies, and the cards that are short."""

    owned_copies: int
    total_copies: int
    pct: float
    short: list[str]
    not_found: list[str]


class DeckBuilderCover(BaseModel):
    """The deck's cover image; ``credit`` and ``card_name`` are set when it came from a card (C9)."""

    url: str
    is_full_card: bool
    credit: str | None
    card_name: str | None = None


class DeckBuilderView(BaseModel):
    """What the Svelte deck builder shows (``deck-builder-data``).

    ``frontend/deck-builder/src/lib/api.ts`` mirrors this model: change both together.
    A new deck has ``id`` None and ``is_new`` True.
    """

    id: int | None
    is_new: bool
    name: str
    format: str
    main: list[DeckBuilderRow]
    sideboard: list[DeckBuilderRow]
    main_total: int
    side_total: int
    total_cards: int
    value: float
    currency_symbol: str
    description: str
    cover: DeckBuilderCover | None
    colors: list[str]
    groups: dict[str, DeckBuilderZoneGroups]
    """The groups of each mode in ``DECK_GROUP_MODES``, so switching needs no request."""
    curve: list[DeckBuilderCurveBar]
    ownership: DeckBuilderOwnership
    checks: list[str]
    warnings: list[str]
    preview: str | None
    """The image of the card with the most copies, else the cover."""
    has_commander: bool = False
    """The format builds decks around a commander: the builder offers the mark."""
    commanders: list[str] = []
    """The marked commanders in the main deck, in order (also in other formats)."""


class DeckBuilderOption(BaseModel):
    """One choice of a menu: its value and its label."""

    value: str
    label: str


class DeckBuilderOptions(BaseModel):
    """The page's options for the builder (``deck-builder-options``), fixed for one visit."""

    formats: list[DeckBuilderOption]
    group_modes: list[DeckBuilderOption]
    group: str
    missing_cards: list[str]


class DraftLine(BaseModel):
    """One card line of an unsaved deck, as the server keeps it (normalized, merged)."""

    name: str
    quantity: int
    is_sideboard: bool


class DraftViewResponse(BaseModel):
    """``POST /api/deck/draft_view``: the draft's lines after the change, and their view."""

    success: bool = True
    cards: list[DraftLine]
    commanders: list[str] = []
    """The draft's commanders after the change; sent back with the next request."""
    view: DeckBuilderView


class DeckCardSavedResponse(BaseModel):
    """``POST /deck/<id>/cards``: the new zone totals and deck value, and the new builder view.

    The top-level totals and value are what the old builder reads; they repeat
    ``view`` and go when the old builder is removed (ticket 08).
    """

    success: bool = True
    main_total: int
    side_total: int
    value: float
    view: DeckBuilderView
    message: str = "Saved"


class DeckSavedResponse(BaseModel):
    """A deck was created or updated (``POST /update_deck``), with its builder view."""

    success: bool = True
    message: str
    deck_id: int | None = None
    missing_cards: list[str] = []
    view: DeckBuilderView | None = None


class DeckClearedResponse(BaseModel):
    """``POST /deck/<id>/clear``: the deck is empty; its builder view."""

    success: bool = True
    message: str = "Deck emptied"
    view: DeckBuilderView


class DeckCoverResponse(BaseModel):
    """``POST /deck/<id>/cover``: the card's art is the cover; the deck's builder view."""

    success: bool = True
    message: str = "Cover changed"
    view: DeckBuilderView


class DeckCommanderResponse(BaseModel):
    """``POST /deck/<id>/commander``: the mark changed; the deck's builder view."""

    success: bool = True
    message: str = "Commander changed"
    view: DeckBuilderView


class DeckCollectionResponse(BaseModel):
    """``POST /deck/<id>/add_to_collection``."""

    success: bool = True
    group_id: int
    group_name: str
    added: int
    missing_cards: list[str]
    message: str


class DraftSavedResponse(BaseModel):
    """``POST /api/deck/save_draft``, with the builder view of the stored deck."""

    success: bool = True
    deck_id: int
    missing_cards: list[str]
    name: str
    view: DeckBuilderView


class DeckRenamedResponse(BaseModel):
    """``POST /api/deck/<id>/rename``."""

    success: bool = True
    name: str


class DeckWarningsResponse(BaseModel):
    """``GET /api/deck/<id>/warnings``."""

    warnings: list[Any]
    format: str | None = None
    error: str | None = None
