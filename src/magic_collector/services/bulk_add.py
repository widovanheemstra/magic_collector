"""Bulk add: turn pasted decklist-style lines into stored printings, then add them to the pool."""

from sqlalchemy.orm import Session

from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.decklist import parse_bulk_add_line
from magic_collector.models import Card
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as repo
from magic_collector.schemas.requests import BulkAddItem
from magic_collector.schemas.responses import ResolveCardsResponse, ResolvedLine
from magic_collector.services import collection
from magic_collector.services.collection import BinderError


def _resolve_card(
    session: Session,
    name: str,
    set_code: str | None = None,
    collector_number: str | None = None,
) -> Card | None:
    """The best stored printing for a parsed line, or None."""
    return cards_repo.best_printing_by_name(
        session,
        normalize_card_name(name) or "",
        set_code=set_code,
        collector_number=collector_number,
        ignore_case=True,
    )


def resolve_lines(session: Session, lines: list[str], force_foil: bool) -> ResolveCardsResponse:
    """Parse and resolve bulk-add lines into a preview list.

    A line that names a printing not stored locally falls back to the best
    printing of that name, with a note. Unparseable lines are left out.
    """
    rows: list[ResolvedLine] = []
    for line in lines:
        parsed = parse_bulk_add_line(line)
        if parsed is None:
            continue
        is_foil = parsed["is_foil"] or force_foil
        card = _resolve_card(
            session, parsed["name_part"], parsed["set_code"], parsed["collector_number"]
        )
        note = None
        if card is None and parsed["set_code"]:
            card = _resolve_card(session, parsed["name_part"])
            if card is not None:
                note = f"Printing ({parsed['set_code']}) not found locally; matched {card.set_code} instead"
        if card is None:
            rows.append(
                ResolvedLine(
                    ok=False,
                    line=line.strip(),
                    quantity=parsed["quantity"],
                    is_foil=is_foil,
                    message="Not found",
                    name_part=parsed["name_part"],
                )
            )
            continue
        rows.append(
            ResolvedLine(
                ok=True,
                line=line.strip(),
                card_id=card.id,
                name=card.name,
                set_code=card.set_code,
                quantity=parsed["quantity"],
                is_foil=is_foil,
                note=note,
            )
        )
    return ResolveCardsResponse(rows=rows, total=sum(r.quantity for r in rows if r.ok))


def bulk_add(
    session: Session, group_id: int, items: list[BulkAddItem], *, owner: int | None = None
) -> int:
    """Add resolved cards to the pool and the binder; returns how many lines were added.

    Additive: quantities merge into existing pool rows. Items without a card id
    or a positive quantity are skipped. The caller commits.
    """
    if repo.get_group(session, group_id, owner=owner) is None:
        raise BinderError("Binder not found", status=404)
    added = 0
    for item in items:
        if not item.card_id or item.quantity <= 0:
            continue
        collection.add_to_pool(
            session, item.card_id, item.quantity, item.is_foil, group_id=group_id, owner=owner
        )
        added += 1
    return added
