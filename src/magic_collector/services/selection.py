"""Selection mode: batch actions on a set of cards picked on a set, search or binder page.

Functions take a ``Session`` and never commit; the caller wraps a write in
``db.unit_of_work()``. Failures raise :class:`ServiceError` with the message
the page shows. Everything works on the ``owner``'s data.
"""

from sqlalchemy.orm import Session

from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as collection_repo
from magic_collector.repositories import decks as decks_repo
from magic_collector.schemas.responses import (
    NamedId,
    PreviewItem,
    PreviewResponse,
    SelectionOptionsResponse,
    SelectionResultResponse,
)
from magic_collector.services import collection
from magic_collector.services.errors import ServiceError


def _selected_cards(session: Session, card_ids: list[str]) -> list[tuple[str, str | None]]:
    """``(id, name)`` of the selected cards that exist, in the order picked."""
    if not card_ids:
        raise ServiceError("No cards selected")
    found = cards_repo.cards_by_ids(session, card_ids)
    cards = [(card_id, found[card_id].name) for card_id in card_ids if card_id in found]
    if not cards:
        raise ServiceError("No valid cards selected")
    return cards


def options(session: Session, *, owner: int | None) -> SelectionOptionsResponse:
    """The binders (not My Collection) and decks the pickers offer."""
    default_id = collection_repo.default_group_id(session, owner=owner)
    binders = [
        NamedId(id=group_id, name=name)
        for group_id, name, *_ in collection_repo.list_binders(session, owner=owner)
        if group_id != default_id
    ]
    decks = [NamedId(id=i, name=n) for i, n in decks_repo.list_deck_names(session, owner=owner)]
    return SelectionOptionsResponse(binders=binders, decks=decks)


def preview_add(session: Session, card_ids: list[str], *, owner: int | None) -> PreviewResponse:
    """Before and after non-foil quantities for adding one copy of each selected card."""
    items = []
    for card_id, name in _selected_cards(session, card_ids):
        before, _foil = collection.get_quantities(session, card_id, owner=owner)
        items.append(PreviewItem(card_id=card_id, name=name, before=before, after=before + 1))
    return PreviewResponse(count=len(items), items=items)


def add_to_collection(
    session: Session, card_ids: list[str], *, owner: int
) -> SelectionResultResponse:
    """Add one non-foil copy of each selected card to My Collection."""
    cards = _selected_cards(session, card_ids)
    for card_id, _name in cards:
        collection.add_to_pool(session, card_id, 1, is_foil=False, owner=owner)
    return SelectionResultResponse(
        added=len(cards), message=f"Added {len(cards)} card(s) to My Collection"
    )


def remove_one_from_collection(
    session: Session, card_ids: list[str], *, owner: int
) -> SelectionResultResponse:
    """Take one copy of each selected owned card out of My Collection.

    The copy is non-foil while the card has non-foil copies, else foil. A card
    whose last copy goes leaves the collection completely, binders included
    (the rule of :func:`collection.set_quantity`). Unowned cards are skipped.
    """
    cards = _selected_cards(session, card_ids)
    removed = 0
    for card_id, _name in cards:
        non_foil, foil = collection.get_quantities(session, card_id, owner=owner)
        if non_foil:
            collection.set_quantity(session, card_id, non_foil - 1, False, owner=owner)
        elif foil:
            collection.set_quantity(session, card_id, foil - 1, True, owner=owner)
        else:
            continue
        removed += 1
    if not removed:
        raise ServiceError("Selected cards are not in My Collection")
    return SelectionResultResponse(
        removed=removed, message=f"Removed one copy of {removed} card(s) from My Collection"
    )


def delete_from_collection(
    session: Session, card_ids: list[str], *, owner: int
) -> SelectionResultResponse:
    """Completely remove the selected owned cards from My Collection and binders."""
    cards = _selected_cards(session, card_ids)
    owned = collection_repo.owned_card_ids(session, [card_id for card_id, _ in cards], owner=owner)
    if not owned:
        raise ServiceError("Selected cards are not in My Collection")
    for card_id in owned:
        collection.remove_completely(session, card_id, owner=owner)
    return SelectionResultResponse(
        removed=len(owned), message=f"Removed {len(owned)} card(s) from My Collection"
    )


def add_to_binder(
    session: Session,
    card_ids: list[str],
    *,
    new_name: str,
    binder_id: int | None,
    owner: int,
) -> SelectionResultResponse:
    """Add the owned selected cards to a binder, creating the binder when ``new_name`` is given."""
    cards = _selected_cards(session, card_ids)
    owned = collection_repo.owned_card_ids(session, [card_id for card_id, _ in cards], owner=owner)
    members = [card_id for card_id, _name in cards if card_id in owned]
    if not members:
        raise ServiceError("Selected cards are not in My Collection yet")
    if new_name:
        binder_id = collection.create_binder(session, new_name, owner=owner)
    elif binder_id is None:
        raise ServiceError("Choose a binder or enter a new name")
    elif not collection.is_custom_binder(session, binder_id, owner=owner):
        raise ServiceError("Binder not found", 404)
    for card_id in members:
        collection.add_membership(session, binder_id, card_id, owner=owner)
    collection.touch_binder(session, binder_id, owner=owner)
    return SelectionResultResponse(
        binder_id=binder_id,
        added=len(members),
        message=f"Added {len(members)} card(s) to binder",
    )


def _cover_art(session: Session, name: str | None) -> str | None:
    """The art crop (else normal image) of the best printing of a card name."""
    card = cards_repo.best_printing_by_name(session, name) if name else None
    images = parse_json_or_none(card.image_uris) if card else None
    return (images or {}).get("art_crop") or (images or {}).get("normal")


def add_to_deck(
    session: Session,
    card_ids: list[str],
    *,
    new_name: str,
    deck_id: int | None,
    owner: int,
) -> SelectionResultResponse:
    """Add one main-deck copy of each selected card to a deck, creating it when named."""
    cards = _selected_cards(session, card_ids)
    if new_name:
        deck_id = decks_repo.create_deck(session, name=new_name, owner=owner)
    elif deck_id is None:
        raise ServiceError("Choose a deck or enter a new name")
    elif decks_repo.get_deck(session, deck_id, owner=owner) is None:
        raise ServiceError("Deck not found", 404)
    for _card_id, name in cards:
        if name is None:
            continue
        row = decks_repo.get_card_row(session, deck_id, name, False, owner=owner)
        if row is None:
            decks_repo.add_cards(session, deck_id, [(name, 1, False)], owner=owner)
        else:
            row.quantity += 1
    deck = decks_repo.get_deck(session, deck_id, owner=owner)
    if deck is not None and not deck.image_url:
        for _card_id, name in cards:
            image = _cover_art(session, name)
            if image:
                decks_repo.set_cover_from_url(session, deck_id, image, owner=owner)
                break
    decks_repo.touch_deck(session, deck_id, owner=owner)
    return SelectionResultResponse(
        deck_id=deck_id, added=len(cards), message=f"Added {len(cards)} card(s) to deck"
    )


def export_lines(session: Session, card_ids: list[str]) -> str:
    """The selection as Arena-format text, one copy per card."""
    return "".join(f"1 {name}\n" for _card_id, name in _selected_cards(session, card_ids))
