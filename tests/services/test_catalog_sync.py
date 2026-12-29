"""Catalog sync service: set/card sync and the bulk loader (ticket 14)."""

import pytest

from magic_collector import cli
from magic_collector.integrations.scryfall import ScryfallPayloadError
from magic_collector.services import catalog_sync

SET = {"id": "s-tst", "code": "tst", "name": "Test Set", "set_type": "core"}


def _card(card_id, name, **extra):
    return {"id": card_id, "name": name, "set": "tst", "set_name": "Test Set", **extra}


def test_load_bulk_uses_the_bulk_file_and_never_single_card_calls(client, db, scryfall):
    scryfall.sets([SET])
    scryfall.bulk([_card("c1", "One"), _card("c2", "Two", prices={"usd": "1.00"})])

    result = catalog_sync.load_bulk()

    assert (result.sets, result.cards, result.failed) == (1, 2, 0)
    assert db.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 2
    assert db.execute("SELECT name FROM sets WHERE code = 'tst'").fetchone()[0] == "Test Set"
    paths = [url for _, url in scryfall.calls]
    assert not any("/cards/" in p and "api.scryfall.com" in p for p in paths)


def test_load_bulk_skips_invalid_cards_and_counts_them(client, db, scryfall):
    scryfall.sets([SET])
    scryfall.bulk([_card("c1", "One"), {"id": "c2"}])  # second has no name

    result = catalog_sync.load_bulk()

    assert (result.cards, result.failed) == (1, 1)


def test_load_bulk_without_bulk_file_entry_fails_clearly(client, scryfall):
    scryfall.sets([SET])
    scryfall.bulk([])
    with pytest.raises(ScryfallPayloadError, match="nope"):
        catalog_sync.load_bulk(bulk_type="nope")


def test_cli_load_bulk_and_backfill_commands(client, db, scryfall, monkeypatch, capsys):
    from conftest import _SETTINGS

    monkeypatch.setattr(cli, "Settings", lambda: _SETTINGS)
    scryfall.sets([SET])
    scryfall.bulk([_card("c1", "One")])

    assert cli.main(["load-bulk", "--yes"]) == 0
    assert "1 cards stored" in capsys.readouterr().out
    assert db.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 1

    assert cli.main(["backfill-a-prefix"]) == 0
    assert "Backfilled 0 card(s)" in capsys.readouterr().out


def test_sync_missing_cards_reports_names_scryfall_does_not_know(client, db, scryfall):
    scryfall.collection([_card("c1", "Known")])
    assert catalog_sync.sync_missing_cards(["Known", "Unknown"]) == ["Unknown"]
    assert db.execute("SELECT name FROM cards").fetchone()[0] == "Known"
