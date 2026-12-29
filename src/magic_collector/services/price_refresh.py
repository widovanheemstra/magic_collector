"""Refresh the prices and legalities of every owned card from Scryfall.

Scryfall updates prices once a day, so a card refreshed less than 24 h ago is
skipped (rule C3; there is no force option). The refresh runs in batches of 75
through ``/cards/collection`` and reports progress as newline-delimited JSON.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import requests
from sqlalchemy.orm import Session

from magic_collector.domain.pricing import (
    format_next_refresh,
    is_price_fresh,
    next_refresh_at,
    utc_now_iso,
)
from magic_collector.integrations import scryfall as scryfall_client
from magic_collector.integrations.scryfall import ScryfallError, ScryfallRateLimited
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as repo
from magic_collector.schemas.responses import (
    PriceDoneEvent,
    PriceErrorEvent,
    PriceProgressEvent,
    PriceRefreshError,
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 75  # Scryfall's /cards/collection limit


@dataclass(frozen=True)
class RefreshPlan:
    """Which owned cards to refresh and how many are fresh enough to skip."""

    card_ids: list[str]
    fresh_stamps: list[str | None]

    @property
    def skipped(self) -> int:
        """Cards skipped because their prices are less than 24 h old."""
        return len(self.fresh_stamps)


def plan_refresh(session: Session, *, owner: int | None = None) -> RefreshPlan:
    """Split the owned cards into those to refresh and those refreshed within 24 h."""
    card_ids: list[str] = []
    fresh: list[str | None] = []
    for card_id, stamp in repo.price_refresh_candidates(session, owner=owner):
        if is_price_fresh(stamp):
            fresh.append(stamp)
        elif card_id:
            card_ids.append(card_id)
    return RefreshPlan(card_ids, fresh)


def _classify(exc: Exception) -> str:
    """A short, human-readable reason for a failed batch."""
    if isinstance(exc, ScryfallRateLimited):
        return "Scryfall is rate limiting us (HTTP 429); stopped. Try again later"
    if isinstance(exc, requests.exceptions.Timeout):
        return "Request timed out after 30s"
    if isinstance(exc, requests.exceptions.HTTPError):
        status = getattr(exc.response, "status_code", None)
        return f"Scryfall returned HTTP {status}" if status else "Scryfall API HTTP error"
    if isinstance(exc, requests.exceptions.RequestException | ScryfallError):
        return "Network error: could not reach Scryfall"
    return "Unexpected error (details are in the server log)"


def _nothing_to_do(plan: RefreshPlan) -> PriceDoneEvent:
    if plan.skipped:
        moment = next_refresh_at(plan.fresh_stamps)
        when = format_next_refresh(moment) if moment else "later"
        message = (
            f"Prices are up to date. Next refresh possible after {when}. "
            "We refresh prices at most once per 24 hours."
        )
    else:
        message = "No cards in collection to update"
    return PriceDoneEvent(
        success=bool(plan.skipped),
        total=0,
        updated=0,
        errors=0,
        skipped=plan.skipped,
        error_details=[],
        message=message,
    )


def refresh_events(session: Session, plan: RefreshPlan) -> Iterator[str]:
    """Run the refresh, yielding one JSON line per event (``progress``, ``error``, ``done``).

    Each batch is committed as it finishes, so an interrupted run keeps its progress.
    """
    card_ids = plan.card_ids
    total = len(card_ids)
    if not card_ids:
        yield _nothing_to_do(plan).model_dump_json() + "\n"
        return

    yield PriceProgressEvent(updated=0, errors=0, total=total).model_dump_json() + "\n"

    updated_count = error_count = 0
    all_errors: list[PriceRefreshError] = []
    # Card ids alone mean nothing to a user: resolve names per batch so every
    # error can name the card it happened to.
    names: dict[str, str | None] = {}

    def label(card_id: str) -> str:
        return names.get(card_id) or card_id

    for start in range(0, total, BATCH_SIZE):
        batch = card_ids[start : start + BATCH_SIZE]
        batch_errors: list[PriceRefreshError] = []
        names.update(repo.card_names(session, batch))
        stop = False
        try:
            response = scryfall_client.request(  # type: ignore[no-untyped-call]
                "POST",
                "/cards/collection",
                json={"identifiers": [{"id": card_id} for card_id in batch]},
            )
            response.raise_for_status()
            result: dict[str, Any] = response.json()
            for card_data in result.get("data", []):
                cards_repo.update_prices(
                    session,
                    card_data.get("id"),
                    card_data.get("prices", {}),
                    card_data.get("legalities", {}),
                    utc_now_iso(),
                )
                updated_count += 1
            # Identifiers Scryfall could not resolve are reported here.
            not_found = result.get("not_found", [])
            for identifier in not_found:
                card_id = identifier.get("id") if isinstance(identifier, dict) else None
                batch_errors.append(
                    PriceRefreshError(
                        card=label(card_id) if card_id else str(identifier),
                        reason="Card not found on Scryfall (deleted or invalid ID)",
                    )
                )
            error_count += len(not_found)
            session.commit()
        except Exception as exc:  # justified: the NDJSON stream must report and go on
            session.rollback()
            reason = _classify(exc)
            logger.warning("Error updating batch starting at %s: %s", start, reason, exc_info=exc)
            error_count += len(batch)
            batch_errors.extend(PriceRefreshError(card=label(c), reason=reason) for c in batch)
            if isinstance(exc, ScryfallRateLimited):
                # Stop the whole run: report the rest as failed, not retried.
                rest = card_ids[start + BATCH_SIZE :]
                error_count += len(rest)
                batch_errors.extend(PriceRefreshError(card=label(c), reason=reason) for c in rest)
                stop = True

        all_errors.extend(batch_errors)
        if batch_errors:
            yield PriceErrorEvent(errors=batch_errors).model_dump_json() + "\n"
        if stop:
            break
        yield (
            PriceProgressEvent(
                updated=updated_count, errors=error_count, total=total
            ).model_dump_json()
            + "\n"
        )

    message = f"Updated prices and legality for {updated_count} cards."
    if error_count:
        message += f" {error_count} cards had errors."
    if plan.skipped:
        message += f" {plan.skipped} cards skipped: we refresh prices at most once per 24 hours."
    yield (
        PriceDoneEvent(
            success=error_count == 0,
            total=total,
            updated=updated_count,
            errors=error_count,
            skipped=plan.skipped,
            error_details=all_errors,
            message=message,
        ).model_dump_json()
        + "\n"
    )
