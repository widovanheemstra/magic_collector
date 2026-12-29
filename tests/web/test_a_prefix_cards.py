"""Ticket 03: "A-" card name normalization, price-twin fallback, backfill.

Seams confirmed with the maintainer (see ticket 03):
* Secondary seam: direct unit tests of the pure helpers
  (card_names.normalize_card_name / normalize_card_faces and
  app.resolve_card_price).
* Primary seam: Flask test client driving ingest, lookups, display and
  values; Scryfall HTTP boundaries are mocked.
* Script ingest paths and the backfill function are exercised directly
  against the throwaway test database.
"""

import json
import os
import re
from types import SimpleNamespace

import pytest

from magic_collector import legacy as app_module
from magic_collector.domain import card_names


def test_normalize_card_name_strips_a_prefix_from_single_and_face_names():
    assert (
        card_names.normalize_card_name("A-Sorin, Imperious Bloodlord")
        == "Sorin, Imperious Bloodlord"
    )
    assert (
        card_names.normalize_card_name("A-Alrund, God of the Cosmos // A-Hakka, Whispering Raven")
        == "Alrund, God of the Cosmos // Hakka, Whispering Raven"
    )
    assert (
        card_names.normalize_card_name("A-Alrund, God of the Cosmos // Hakka, Whispering Raven")
        == "Alrund, God of the Cosmos // Hakka, Whispering Raven"
    )
    assert (
        card_names.normalize_card_name("Alrund, God of the Cosmos // Hakka, Whispering Raven")
        == "Alrund, God of the Cosmos // Hakka, Whispering Raven"
    )
    assert card_names.normalize_card_name("Arcane Signet") == "Arcane Signet"
    assert card_names.normalize_card_name("") == ""


def test_normalize_card_faces_strips_prefix_from_each_face_without_mutating_input():
    faces = [
        {
            "name": "A-Alrund, God of the Cosmos",
            "mana_cost": "{3}{U}{U}",
            "image_uris": {"normal": "https://img/front.jpg"},
        },
        {"name": "A-Hakka, Whispering Raven", "mana_cost": "{1}{U}"},
    ]
    normalized = card_names.normalize_card_faces(faces)
    assert [f["name"] for f in normalized] == [
        "Alrund, God of the Cosmos",
        "Hakka, Whispering Raven",
    ]
    assert normalized[0]["mana_cost"] == "{3}{U}{U}"
    assert normalized[0]["image_uris"] == {"normal": "https://img/front.jpg"}
    assert faces[0]["name"] == "A-Alrund, God of the Cosmos"


# --- Scryfall payload fixtures (the external boundary that gets mocked) -----


def _card_payload(
    card_id="a-sorin",
    name="A-Sorin, Imperious Bloodlord",
    set_code="m20",
    set_name="Core Set 2020",
    collector_number="A-115",
    prices=None,
    oracle_text="Arena card text",
    card_faces=None,
    image_uris=None,
):
    payload = {
        "id": card_id,
        "name": name,
        "set": set_code,
        "set_id": set_code.upper(),
        "set_name": set_name,
        "collector_number": collector_number,
        "rarity": "mythic",
        "mana_cost": "{2}{B}",
        "cmc": 3,
        "type_line": "Legendary Planeswalker — Sorin",
        "oracle_text": oracle_text,
        "colors": ["B"],
        "color_identity": ["B"],
        "legalities": {},
        "games": ["paper"],
        "finishes": ["nonfoil", "foil"],
        "prices": prices
        if prices is not None
        else {
            "usd": None,
            "usd_foil": None,
            "eur": None,
            "eur_foil": None,
            "tix": None,
        },
        "image_uris": image_uris or {"normal": f"https://img/{card_id}.jpg"},
    }
    if card_faces is not None:
        payload["card_faces"] = card_faces
    return payload


def _dfc_payload():
    return _card_payload(
        card_id="a-alrund",
        name="A-Alrund, God of the Cosmos // A-Hakka, Whispering Raven",
        set_code="khm",
        set_name="Kaldheim",
        collector_number="A-40",
        card_faces=[
            {
                "name": "A-Alrund, God of the Cosmos",
                "mana_cost": "{3}{U}{U}",
                "type_line": "Legendary Creature — God",
                "oracle_text": "Front face text",
                "image_uris": {"normal": "https://img/a-alrund-front.jpg"},
            },
            {
                "name": "A-Hakka, Whispering Raven",
                "mana_cost": "{1}{U}",
                "type_line": "Creature — Bird",
                "oracle_text": "Back face text",
                "image_uris": {"normal": "https://img/a-hakka-back.jpg"},
            },
        ],
    )


def test_set_bulk_ingest_normalizes_a_prefix_names_and_card_faces(client, seed, monkeypatch):
    seed.set("khm", "Kaldheim")
    monkeypatch.setattr(app_module, "get_cards_by_set", lambda set_code: [_dfc_payload()])

    resp = client.post("/fetch_cards/khm")
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    detail = client.get(
        "/api/card_by_name",
        query_string={
            "name": "Alrund, God of the Cosmos // Hakka, Whispering Raven",
        },
    )
    assert detail.status_code == 200
    data = detail.get_json()["card"]
    assert data["id"] == "a-alrund"
    assert data["name"] == "Alrund, God of the Cosmos // Hakka, Whispering Raven"
    assert [f["name"] for f in data["card_faces"]] == [
        "Alrund, God of the Cosmos",
        "Hakka, Whispering Raven",
    ]


def test_single_card_refresh_normalizes_a_prefix_name(client, seed, monkeypatch):
    seed.set("m20", "Core Set 2020")
    monkeypatch.setattr(
        app_module,
        "get_card_from_scryfall",
        lambda card_id: _card_payload(card_id=card_id, name="A-Sorin, Imperious Bloodlord"),
    )

    resp = client.get("/refresh_card/a-sorin")
    assert resp.status_code == 200

    detail = client.get("/api/card_by_name", query_string={"name": "Sorin, Imperious Bloodlord"})
    assert detail.status_code == 200
    assert detail.get_json()["card"]["name"] == "Sorin, Imperious Bloodlord"


def test_bulk_loader_script_store_cards_normalizes_a_prefix_names_and_faces(
    client, seed, monkeypatch
):
    seed.set("khm", "Kaldheim")
    import load_bulk_cards

    monkeypatch.setattr(load_bulk_cards, "DATABASE", app_module.DATABASE)

    success, errors = load_bulk_cards.store_cards([_dfc_payload()])
    assert (success, errors) == (1, 0)

    names = client.get("/api/card_names", query_string={"q": "Alrund"}).get_json()["names"]
    assert names == ["Alrund, God of the Cosmos // Hakka, Whispering Raven"]
    detail = client.get(
        "/api/card_by_name",
        query_string={
            "name": "Alrund, God of the Cosmos // Hakka, Whispering Raven",
        },
    ).get_json()["card"]
    assert [f["name"] for f in detail["card_faces"]] == [
        "Alrund, God of the Cosmos",
        "Hakka, Whispering Raven",
    ]


def test_resolve_card_price_uses_own_price_else_normalized_twin():
    own_null = json.dumps(
        {"usd": None, "eur": None, "usd_foil": None, "eur_foil": None, "tix": None}
    )
    twin = json.dumps(
        {"usd": "4.89", "eur": "3.66", "usd_foil": "9.58", "eur_foil": "9.70", "tix": None}
    )

    assert app_module.resolve_card_price(own_null, twin, False, "USD") == 4.89
    assert app_module.resolve_card_price(own_null, twin, True, "USD") == 9.58
    assert app_module.resolve_card_price(own_null, twin, False, "EUR") == 3.66
    assert app_module.resolve_card_price(own_null, twin, True, "EUR") == 9.70

    own = json.dumps({"usd": "0.25", "usd_foil": None, "eur": None, "eur_foil": None})
    assert app_module.resolve_card_price(own, twin, False, "USD") == 0.25
    # Foil falls back to the card's own non-foil price before the twin's.
    assert app_module.resolve_card_price(own, twin, True, "USD") == 0.25
    assert app_module.resolve_card_price(own_null, None, False, "USD") is None


@pytest.fixture
def arena_twin_world(client, seed, monkeypatch):
    """Paper twin with prices plus an Arena "A-" card ingested with null prices."""
    seed.set("war", "War of the Spark")
    seed.set("m20", "Core Set 2020")
    paper_id = seed.card(
        "Karn, the Great Creator",
        set_code="war",
        collector_number="1",
        rarity="mythic",
        mana_cost="{4}",
        cmc=4,
        type_line="Legendary Planeswalker — Karn",
        oracle_text="Paper twin text",
        colors=[],
        color_identity=[],
        prices={"usd": "4.89", "eur": "3.66", "usd_foil": "9.58", "eur_foil": "9.70"},
    )
    monkeypatch.setattr(
        app_module,
        "get_cards_by_set",
        lambda set_code: [
            _card_payload(
                card_id="a-karn",
                name="A-Karn, the Great Creator",
                set_code="m20",
                collector_number="A-1",
                oracle_text="Arena text",
                prices={"usd": None, "usd_foil": None, "eur": None, "eur_foil": None, "tix": None},
            )
        ],
    )
    assert client.post("/fetch_cards/m20").get_json()["success"] is True
    return SimpleNamespace(paper_id=paper_id, arena_id="a-karn")


def test_collection_value_and_tiles_use_twin_price_for_null_price_a_card(
    client, seed, arena_twin_world
):
    seed.quantity(arena_twin_world.arena_id, 2)

    # 2 x $4.89 on the home summary and the collection binder value.
    assert "$9.78" in client.get("/").get_data(as_text=True)
    collection_html = client.get("/collection").get_data(as_text=True)
    assert "$9.78" in collection_html

    group_html = client.get(f"/collection/{seed.my_collection()}").get_data(as_text=True)
    assert "$4.89" in group_html  # unit price on the card row
    assert "$9.78" in group_html  # line/total value

    set_html = client.get("/cards/m20").get_data(as_text=True)
    assert "$9.78" in set_html


def test_card_detail_price_strip_uses_twin_price(client, arena_twin_world):
    html = client.get(f"/card/{arena_twin_world.arena_id}").get_data(as_text=True)
    assert "4.89" in html  # USD non-foil from the twin
    assert "3.66" in html  # EUR non-foil from the twin


def test_deck_value_and_add_search_use_twin_price(client, seed, arena_twin_world):
    deck_id = seed.deck("Karn Deck", main=[("Karn, the Great Creator", 2)])

    assert "$9.78" in client.get("/decks").get_data(as_text=True)
    assert "$9.78" in client.get(f"/deck/{deck_id}").get_data(as_text=True)

    results = client.get("/api/card_search", query_string={"q": "Karn"}).get_json()["results"]
    karn_prices = [r["price"] for r in results if r["name"] == "Karn, the Great Creator"]
    assert karn_prices and all(price == 4.89 for price in karn_prices)


class _FakeScryfallResponse:
    status_code = 200
    headers = {}

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _collection_response(*payloads):
    return _FakeScryfallResponse({"data": list(payloads), "not_found": []})


def test_quick_find_and_autocomplete_find_formerly_a_card_by_normalized_name(
    client, seed, monkeypatch
):
    seed.set("war", "War of the Spark")
    monkeypatch.setattr(
        app_module,
        "get_card_from_scryfall",
        lambda card_id: _card_payload(
            card_id="a-teferi", name="A-Teferi, Time Raveler", set_code="war"
        ),
    )
    assert client.get("/refresh_card/a-teferi").status_code == 200

    assert client.get("/api/card_names", query_string={"q": "Teferi"}).get_json()["names"] == [
        "Teferi, Time Raveler",
    ]
    # Typed with the prefix, autocomplete still finds the normalized card.
    assert client.get("/api/card_names", query_string={"q": "A-Teferi"}).get_json()["names"] == [
        "Teferi, Time Raveler",
    ]

    by_name = client.get("/api/card_by_name", query_string={"name": "Teferi, Time Raveler"})
    assert by_name.status_code == 200
    assert by_name.get_json()["card"]["id"] == "a-teferi"

    by_prefixed = client.get("/api/card_by_name", query_string={"name": "A-Teferi, Time Raveler"})
    assert by_prefixed.status_code == 200
    assert by_prefixed.get_json()["card"]["id"] == "a-teferi"


def test_deck_add_card_normalizes_entered_name_and_syncs_card(
    client, seed, sample_data, monkeypatch
):
    seed.set("war", "War of the Spark")
    payload = _card_payload(card_id="a-teferi", name="A-Teferi, Time Raveler", set_code="war")
    monkeypatch.setattr(
        app_module.scryfall_client.requests,
        "request",
        lambda *args, **kwargs: _collection_response(payload),
    )

    resp = client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={
            "name": "A-Teferi, Time Raveler",
            "quantity": 2,
            "is_sideboard": False,
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert 'data-name="Teferi, Time Raveler"' in html
    assert "A-Teferi" not in html

    # A second add typed with the prefix merges into the normalized row
    # (this endpoint sets the row quantity rather than adding to it).
    resp = client.post(
        f"/deck/{sample_data.deck_id}/cards",
        json={
            "name": "A-Teferi, Time Raveler",
            "quantity": 3,
            "is_sideboard": False,
        },
    )
    assert resp.get_json()["success"] is True
    html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert html.count('data-name="Teferi, Time Raveler"') == 1
    assert 'data-qty="3"' in html
    assert "A-Teferi" not in html


def test_paste_decklist_normalizes_entered_a_prefix_names(client, seed, monkeypatch):
    seed.set("war", "War of the Spark")
    payload = _card_payload(card_id="a-teferi", name="A-Teferi, Time Raveler", set_code="war")
    monkeypatch.setattr(
        app_module.scryfall_client.requests,
        "request",
        lambda *args, **kwargs: _collection_response(payload),
    )

    resp = client.post(
        "/update_deck",
        data={
            "name": "Pasted Deck",
            "format": "standard",
            "main_deck_text": "4 A-Teferi, Time Raveler",
            "sideboard_text": "",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["missing_cards"] == []

    html = client.get(f"/deck/{data['deck_id']}").get_data(as_text=True)
    assert "Teferi, Time Raveler" in html
    assert "A-Teferi" not in html


def test_deck_validation_accepts_formerly_a_card_by_normalized_name(client, seed, monkeypatch):
    seed.set("war", "War of the Spark")
    monkeypatch.setattr(
        app_module,
        "get_card_from_scryfall",
        lambda card_id: _card_payload(
            card_id="a-teferi", name="A-Teferi, Time Raveler", set_code="war"
        ),
    )
    assert client.get("/refresh_card/a-teferi").status_code == 200

    # The card exists locally: no Scryfall lookup may happen.
    monkeypatch.setattr(
        app_module.scryfall_client.requests,
        "request",
        lambda *a, **k: pytest.fail("unexpected Scryfall call"),
    )
    resp = client.post(
        "/update_deck",
        data={
            "name": "Valid Deck",
            "format": "standard",
            "main_deck_text": "4 Teferi, Time Raveler",
            "sideboard_text": "",
        },
    )
    data = resp.get_json()
    assert data["success"] is True
    assert data["missing_cards"] == []
    html = client.get(f"/deck/{data['deck_id']}").get_data(as_text=True)
    assert 'data-name="Teferi, Time Raveler"' in html
    assert "Not found" not in html


def test_bulk_add_resolver_normalizes_entered_a_prefix_name(client, seed, monkeypatch):
    seed.set("m20", "Core Set 2020")
    monkeypatch.setattr(
        app_module,
        "get_card_from_scryfall",
        lambda card_id: _card_payload(
            card_id="a-karn", name="A-Karn, the Great Creator", set_code="m20"
        ),
    )
    assert client.get("/refresh_card/a-karn").status_code == 200

    resp = client.post("/api/resolve_cards", json={"lines": ["2 A-Karn, the Great Creator"]})
    row = resp.get_json()["rows"][0]
    assert row["ok"] is True
    assert row["name"] == "Karn, the Great Creator"
    assert row["quantity"] == 2


def test_add_deck_stores_normalized_names(client, seed, sample_data, monkeypatch):
    seed.set("war", "War of the Spark")
    monkeypatch.setattr(
        app_module,
        "get_card_from_scryfall",
        lambda card_id: _card_payload(
            card_id="a-teferi", name="A-Teferi, Time Raveler", set_code="war"
        ),
    )
    assert client.get("/refresh_card/a-teferi").status_code == 200

    resp = client.post(
        "/add_deck",
        json={
            "name": "Added Deck",
            "main_deck": [{"name": "A-Teferi, Time Raveler", "quantity": 2}],
        },
    )
    assert resp.get_json()["success"] is True

    decks_html = client.get("/decks").get_data(as_text=True)
    new_ids = set(re.findall(r'href="/deck/(\d+)"', decks_html)) - {str(sample_data.deck_id)}
    assert len(new_ids) == 1
    html = client.get(f"/deck/{new_ids.pop()}").get_data(as_text=True)
    assert 'data-name="Teferi, Time Raveler"' in html
    assert "A-Teferi" not in html


def test_backfill_refetches_a_prefix_rows_by_scryfall_id_and_is_idempotent(
    client, seed, monkeypatch
):
    seed.set("m20", "Core Set 2020")
    legacy_id = seed.card(
        "A-Sorin, Imperious Bloodlord",
        set_code="m20",
        collector_number="A-115",
        oracle_text="Old arena text",
        prices={"usd": None, "eur": None, "usd_foil": None, "eur_foil": None, "tix": None},
    )
    # Legacy deck entry referenced the old "A-" name.
    deck_id = seed.deck("Legacy Deck", main=[("A-Sorin, Imperious Bloodlord", 2)])

    fetched = []

    def fake_fetch(card_id):
        fetched.append(card_id)
        return _card_payload(
            card_id=card_id,
            name="A-Sorin, Imperious Bloodlord",
            set_code="m20",
            oracle_text="Backfilled arena text",
            prices={"usd": "12.50", "eur": "11.00", "usd_foil": "20.00", "eur_foil": "18.00"},
            image_uris={"normal": "https://img/a-sorin-backfilled.jpg"},
        )

    monkeypatch.setattr(app_module, "get_card_from_scryfall", fake_fetch)

    first = app_module.backfill_a_prefix_cards()
    assert first["updated"] == 1
    assert first["failed"] == []
    assert fetched == [legacy_id]

    detail = client.get("/api/card_by_name", query_string={"name": "Sorin, Imperious Bloodlord"})
    assert detail.status_code == 200
    card = detail.get_json()["card"]
    assert card["name"] == "Sorin, Imperious Bloodlord"
    assert card["prices"]["usd"] == "12.50"
    assert "Backfilled arena text" in client.get(f"/card/{legacy_id}").get_data(as_text=True)

    deck_html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    assert 'data-name="Sorin, Imperious Bloodlord"' in deck_html
    assert "A-Sorin" not in deck_html

    # Second run is a no-op: nothing left to fetch or write.
    second = app_module.backfill_a_prefix_cards()
    assert second["updated"] == 0
    assert second["failed"] == []
    assert fetched == [legacy_id]


def test_price_fallback_normalizes_twin_lookup_for_unbackfilled_a_row(client, seed):
    seed.set("war", "War of the Spark")
    seed.set("m20", "Core Set 2020")
    seed.card(
        "Karn, the Great Creator",
        set_code="war",
        collector_number="1",
        prices={"usd": "4.89", "eur": "3.66", "usd_foil": "9.58", "eur_foil": "9.70"},
    )
    legacy_id = seed.card(
        "A-Karn, the Great Creator",
        set_code="m20",
        collector_number="A-1",
        prices={"usd": None, "eur": None, "usd_foil": None, "eur_foil": None, "tix": None},
    )
    seed.quantity(legacy_id, 2)

    # No backfill has run: the fallback lookup normalizes the name itself.
    assert "$9.78" in client.get("/collection").get_data(as_text=True)


def test_deck_value_and_rows_resolve_unbackfilled_a_prefix_deck_names(client, seed):
    seed.set("war", "War of the Spark")
    seed.card(
        "Karn, the Great Creator",
        set_code="war",
        collector_number="1",
        prices={"usd": "4.89", "eur": "3.66", "usd_foil": "9.58", "eur_foil": "9.70"},
    )
    deck_id = seed.deck("Legacy Name Deck", main=[("A-Karn, the Great Creator", 2)])

    assert "$9.78" in client.get("/decks").get_data(as_text=True)
    html = client.get(f"/deck/{deck_id}").get_data(as_text=True)
    assert 'data-name="Karn, the Great Creator"' in html
    assert "A-Karn" not in html
    assert "$9.78" in html


def test_backfill_repairs_cards_scryfall_no_longer_serves_in_place(client, seed, db, monkeypatch):
    seed.set("m20", "Core Set 2020")
    seed.set("khm", "Kaldheim")
    plain_id = seed.card(
        "A-Sorin, Imperious Bloodlord",
        set_code="m20",
        collector_number="A-115",
        oracle_text="Stored arena text",
        image_uris={"normal": "https://img/a-sorin-stored.jpg"},
        prices={"usd": None, "eur": None, "usd_foil": None, "eur_foil": None, "tix": None},
    )
    dfc_id = seed.card(
        "Alrund, God of the Cosmos // Hakka, Whispering Raven",
        set_code="khm",
        collector_number="A-40",
        card_faces=[
            {"name": "A-Alrund, God of the Cosmos", "type_line": "Legendary Creature — God"},
            {"name": "A-Hakka, Whispering Raven", "type_line": "Creature — Bird"},
        ],
        prices={"usd": None, "eur": None, "usd_foil": None, "eur_foil": None, "tix": None},
    )
    db.execute(
        "UPDATE cards SET created_at = '2024-01-01 00:00:00' WHERE id IN (?, ?)", (plain_id, dfc_id)
    )
    db.commit()

    fetched = []

    def fake_fetch(card_id):
        fetched.append(card_id)
        return None  # Scryfall answers 404: Arena cards are no longer served

    monkeypatch.setattr(app_module, "get_card_from_scryfall", fake_fetch)

    first = app_module.backfill_a_prefix_cards()
    assert first["updated"] == 2
    assert first["refetched"] == 0
    assert first["repaired"] == 2
    assert first["failed"] == []

    plain = db.execute(
        "SELECT name, oracle_text, image_uris, created_at FROM cards WHERE id = ?", (plain_id,)
    ).fetchone()
    assert plain["name"] == "Sorin, Imperious Bloodlord"
    assert plain["oracle_text"] == "Stored arena text"
    assert "a-sorin-stored.jpg" in plain["image_uris"]
    assert plain["created_at"] == "2024-01-01 00:00:00"

    dfc = db.execute("SELECT card_faces FROM cards WHERE id = ?", (dfc_id,)).fetchone()
    assert [f["name"] for f in json.loads(dfc["card_faces"])] == [
        "Alrund, God of the Cosmos",
        "Hakka, Whispering Raven",
    ]

    detail = client.get(
        "/api/card_by_name",
        query_string={
            "name": "Sorin, Imperious Bloodlord",
        },
    ).get_json()["card"]
    assert detail["name"] == "Sorin, Imperious Bloodlord"

    # Second run finds nothing left to fix and makes no further Scryfall calls.
    second = app_module.backfill_a_prefix_cards()
    assert second["updated"] == 0
    assert second["repaired"] == 0
    assert fetched == [plain_id, dfc_id]


def test_backfill_fixes_double_faced_rows_preserves_created_at_and_is_idempotent(
    client, seed, db, monkeypatch
):
    seed.set("khm", "Kaldheim")
    legacy_id = seed.card(
        "Alrund, God of the Cosmos // Hakka, Whispering Raven",
        set_code="khm",
        collector_number="A-40",
        card_faces=[
            {
                "name": "A-Alrund, God of the Cosmos",
                "type_line": "Legendary Creature — God",
                "image_uris": {"normal": "https://img/front.jpg"},
            },
            {
                "name": "A-Hakka, Whispering Raven",
                "type_line": "Creature — Bird",
                "image_uris": {"normal": "https://img/back.jpg"},
            },
        ],
        prices={"usd": None, "eur": None, "usd_foil": None, "eur_foil": None, "tix": None},
    )
    db.execute("UPDATE cards SET created_at = '2024-01-01 00:00:00' WHERE id = ?", (legacy_id,))
    db.commit()

    fetched = []

    def fake_fetch(card_id):
        fetched.append(card_id)
        payload = _dfc_payload()
        payload["id"] = card_id
        return payload

    monkeypatch.setattr(app_module, "get_card_from_scryfall", fake_fetch)

    first = app_module.backfill_a_prefix_cards()
    assert first["updated"] == 1
    assert fetched == [legacy_id]

    row = db.execute(
        "SELECT name, card_faces, created_at FROM cards WHERE id = ?", (legacy_id,)
    ).fetchone()
    assert row["name"] == "Alrund, God of the Cosmos // Hakka, Whispering Raven"
    assert [f["name"] for f in json.loads(row["card_faces"])] == [
        "Alrund, God of the Cosmos",
        "Hakka, Whispering Raven",
    ]
    assert row["created_at"] == "2024-01-01 00:00:00"

    second = app_module.backfill_a_prefix_cards()
    assert second["updated"] == 0
    assert fetched == [legacy_id]
