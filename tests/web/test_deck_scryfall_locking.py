"""Deck routes never hold the database write lock while they wait on Scryfall.

A slow or rate-limited Scryfall answer would otherwise freeze every other write
(SQLite has one writer). The fake transport probes the lock on every request.
"""

import sqlite3

import pytest

from conftest import DATABASE


@pytest.fixture
def lock_probe(scryfall, monkeypatch):
    """Record, per Scryfall request, whether another connection could start a write."""
    from magic_collector.integrations import scryfall as scryfall_client

    held = []
    original = scryfall._answer

    def probe(method, url, **kwargs):
        conn = sqlite3.connect(DATABASE, timeout=0)
        try:
            conn.execute("BEGIN IMMEDIATE")
            held.append(False)
            conn.rollback()
        except sqlite3.OperationalError:
            held.append(True)
        finally:
            conn.close()
        return original(method, url, **kwargs)

    monkeypatch.setattr(scryfall_client.requests, "request", probe)
    return held


def test_card_change_fetches_before_writing(client, sample_data, lock_probe):
    resp = client.post(
        f"/deck/{sample_data.deck_id}/cards", json={"name": "Unknown One", "quantity": 1}
    )
    assert resp.status_code == 400  # not found on Scryfall
    assert lock_probe and not any(lock_probe)


def test_saving_a_draft_fetches_before_writing(client, sample_data, lock_probe):
    resp = client.post(
        "/api/deck/save_draft",
        json={"name": "Draft", "cards": [{"name": "Unknown Two", "quantity": 2}]},
    )
    assert resp.status_code == 200
    assert lock_probe and not any(lock_probe)


def test_saving_the_form_fetches_before_writing(client, sample_data, lock_probe):
    resp = client.post(
        "/update_deck",
        data={
            "deck_id": str(sample_data.deck_id),
            "name": "Edited",
            "main_deck_text": "1 Unknown Three",
            "sideboard_text": "",
        },
    )
    assert resp.status_code == 200
    assert lock_probe and not any(lock_probe)


def test_adding_a_deck_to_the_collection_fetches_before_writing(client, seed, lock_probe):
    deck_id = seed.deck("Unknown deck", main=[("Unknown Four", 1)])
    resp = client.post(f"/deck/{deck_id}/add_to_collection")
    assert resp.status_code == 200
    assert lock_probe and not any(lock_probe)
