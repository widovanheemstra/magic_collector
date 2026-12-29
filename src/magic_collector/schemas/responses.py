"""Response schemas: JSON bodies are built from these, never from ad-hoc dicts."""

from pydantic import BaseModel, ConfigDict

from magic_collector.schemas.requests import FieldError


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
    """Answer to invalid JSON input (HTTP 400)."""

    errors: list[FieldError]
