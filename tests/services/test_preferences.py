"""Preferences and database-stats services (ticket 16)."""

import pytest
from pydantic import ValidationError

from magic_collector.schemas.requests import CurrencyChoice, ThemeChoice, field_errors
from magic_collector.services import database_stats, preferences


def test_defaults_when_nothing_is_stored(session):
    assert preferences.get_currency(session) == "USD"
    assert preferences.get_theme(session) == "light"


def test_saved_values_round_trip_and_update_in_place(session):
    preferences.save_currency(session, "EUR")
    preferences.save_currency(session, "USD")
    preferences.save_theme(session, "system")
    assert preferences.get_currency(session) == "USD"
    assert preferences.get_theme(session) == "system"


def test_stored_setting_wins_over_the_legacy_cookie(session):
    assert preferences.get_currency(session, cookie="EUR") == "EUR"
    preferences.save_currency(session, "USD")
    assert preferences.get_currency(session, cookie="EUR") == "USD"


def test_garbage_in_storage_falls_back_to_defaults(session):
    preferences.set_setting(session, "currency", "XXX")
    preferences.set_setting(session, "theme", "neon")
    assert preferences.get_currency(session) == "USD"
    assert preferences.get_theme(session) == "light"


def test_generic_setting_helpers(session):
    assert preferences.get_setting(session, "k", "fallback") == "fallback"
    preferences.set_setting(session, "k", 5)
    assert preferences.get_setting(session, "k") == "5"
    preferences.set_setting(session, "k", None)
    assert preferences.get_setting(session, "k", "fallback") == "fallback"


def test_database_stats_count_rows(session, sample_data):
    stats = database_stats.get_database_stats(session)
    assert (stats.total_cards, stats.total_sets, stats.total_decks) == (3, 2, 1)
    assert stats.collection_cards > 0


def test_choices_normalize_case_and_reject_unknown_values():
    assert CurrencyChoice(currency=" eur ").currency == "EUR"
    assert ThemeChoice(theme="DARK").theme == "dark"
    with pytest.raises(ValidationError) as excinfo:
        ThemeChoice(theme="neon")
    [error] = field_errors(excinfo.value)
    assert error.field == "theme"
    assert error.message
