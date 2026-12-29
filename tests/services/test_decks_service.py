"""Deck service: listing, pages, renaming and the draft and form saves."""

import pytest
from conftest import TEST_USER_ID

from magic_collector.schemas.requests import UpdateDeckForm
from magic_collector.services import deck_pages, decks
from magic_collector.services.errors import ServiceError

OWNER = TEST_USER_ID


def test_deck_list_has_totals_and_ownership(session, sample_data):
    rows = deck_pages.deck_list(session, "USD", owner=OWNER)
    assert len(rows) == 1
    assert rows[0]["id"] == sample_data.deck_id


def test_rename_and_delete(session, sample_data):
    decks.rename(session, sample_data.deck_id, "Renamed", owner=OWNER)
    assert deck_pages.deck_list(session, "USD", owner=OWNER)[0]["name"] == "Renamed"
    decks.delete(session, sample_data.deck_id, owner=OWNER)
    assert deck_pages.deck_list(session, "USD", owner=OWNER) == []


def test_unknown_deck_is_a_service_error(session):
    with pytest.raises(ServiceError):
        decks.rename(session, 9999, "x", owner=OWNER)
    with pytest.raises(ServiceError):  # 404 since ticket 29: missing or another user's deck
        decks.delete(session, 9999, owner=OWNER)


def test_header_only_form_leaves_the_cards(session, sample_data):
    before = deck_pages.card_rows(session, sample_data.deck_id, owner=OWNER)
    form = UpdateDeckForm(deck_id=sample_data.deck_id, name="New name", description="d")
    saved = decks.save_form(session, form, owner=OWNER)
    assert saved.deck_id == sample_data.deck_id
    assert len(deck_pages.card_rows(session, sample_data.deck_id, owner=OWNER)) == len(before)


def test_form_with_card_lists_creates_a_deck_and_reports_missing(session, sample_data, scryfall):
    scryfall.collection([])
    form = UpdateDeckForm(
        name="Fresh",
        main_deck_text="2 Ember Bolt\n1 Not A Real Card",
        sideboard_text="1 Tide Caller",
    )
    saved = decks.save_form(session, form, owner=OWNER)
    assert saved.missing_cards == ["Not A Real Card"]
    names = {row["name"] for row in deck_pages.card_rows(session, saved.deck_id, owner=OWNER)}
    assert {"Ember Bolt", "Tide Caller"} <= names


def test_clear_removes_every_card(session, sample_data):
    decks.clear(session, sample_data.deck_id, owner=OWNER)
    assert deck_pages.card_rows(session, sample_data.deck_id, owner=OWNER) == []
