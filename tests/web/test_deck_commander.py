"""The commander of a Commander-style deck (deck-builder-fixes 02).

The owner marks up to two main-deck cards as commanders (POST /deck/<id>/commander,
or the ``commander`` edit of a draft); a pasted list marks them from a ``Commander``
section, or takes its first card. The identity check uses the marked cards.
"""

import pytest
from conftest import builder_view

LEGENDS = {
    "Suki, Kyoshi Warrior": (["G", "W"], "Legendary Creature — Human Warrior Ally"),
    "Aang, the Last Airbender": (["W"], "Legendary Creature — Human Avatar Ally"),
    "Toph, the Blind Bandit": (["G"], "Legendary Creature — Human Warrior Ally"),
}


@pytest.fixture
def suki(seed):
    """The reported deck, cut down: Suki (GW) leads; Aang (W) sorts first by name."""
    for name, (identity, type_line) in LEGENDS.items():
        seed.card(name, type_line=type_line, color_identity=identity, rarity="rare")
    seed.card("Shared Roots", type_line="Sorcery", color_identity=["G"])
    seed.card("Forest", type_line="Basic Land — Forest")
    seed.card("Plains", type_line="Basic Land — Plains")
    return seed


def _deck(seed, commanders=(), format="commander"):
    return seed.deck(
        "Suki Deck",
        main=[*LEGENDS, "Shared Roots", ("Forest", 48), ("Plains", 48)],
        sideboard=["Shared Roots"],
        format=format,
        commanders=commanders,
    )


def _marks(db, deck_id):
    return [
        r["card_name"]
        for r in db.execute(
            "SELECT card_name FROM deck_cards WHERE deck_id = ? AND is_commander ORDER BY id",
            (deck_id,),
        )
    ]


def _mark(client, deck_id, name, commander=True):
    return client.post(f"/deck/{deck_id}/commander", json={"name": name, "commander": commander})


def test_marking_suki_clears_the_identity_warning_the_old_guess_gave(client, suki, db):
    deck_id = _deck(suki)
    assert builder_view(client, deck_id)["warnings"] == ["No commander chosen"]

    resp = _mark(client, deck_id, "Suki, Kyoshi Warrior")
    assert resp.status_code == 200
    view = resp.get_json()["view"]
    assert view["warnings"] == []
    assert view["commanders"] == ["Suki, Kyoshi Warrior"]
    assert view["has_commander"] is True
    assert [r["name"] for r in view["main"] if r["is_commander"]] == ["Suki, Kyoshi Warrior"]
    assert view["groups"]["type"]["main"][0] == {
        "title": "Commander",
        "names": ["Suki, Kyoshi Warrior"],
    }
    assert _marks(db, deck_id) == ["Suki, Kyoshi Warrior"]


def test_a_white_commander_flags_the_green_cards(client, suki):
    deck_id = _deck(suki, commanders=["Aang, the Last Airbender"])
    [warning] = builder_view(client, deck_id)["warnings"]
    assert warning.startswith("Outside the color identity of Aang, the Last Airbender (W): ")
    assert "Shared Roots" in warning and "Toph, the Blind Bandit" in warning


def test_a_third_commander_and_a_card_outside_the_main_deck_are_refused(client, suki, db):
    deck_id = _deck(suki, commanders=["Aang, the Last Airbender", "Toph, the Blind Bandit"])
    resp = _mark(client, deck_id, "Suki, Kyoshi Warrior")
    assert resp.status_code == 400
    assert resp.get_json()["message"] == "A deck has at most two commanders"
    resp = _mark(client, deck_id, "Lightning Bolt")
    assert resp.status_code == 400
    assert "not in the main deck" in resp.get_json()["message"]
    assert _marks(db, deck_id) == ["Aang, the Last Airbender", "Toph, the Blind Bandit"]

    assert _mark(client, deck_id, "Aang, the Last Airbender", commander=False).status_code == 200
    assert _marks(db, deck_id) == ["Toph, the Blind Bandit"]


def test_moving_or_removing_a_commander_clears_its_mark(client, suki, db):
    deck_id = _deck(suki, commanders=["Suki, Kyoshi Warrior", "Toph, the Blind Bandit"])
    client.post(
        f"/deck/{deck_id}/cards",
        json={"name": "Suki, Kyoshi Warrior", "quantity": 1, "is_sideboard": True, "move": True},
    )
    client.post(f"/deck/{deck_id}/cards", json={"name": "Toph, the Blind Bandit", "quantity": 0})
    assert _marks(db, deck_id) == []
    # Moved back, it is not a commander again by itself.
    client.post(
        f"/deck/{deck_id}/cards",
        json={"name": "Suki, Kyoshi Warrior", "quantity": 1, "move": True},
    )
    assert _marks(db, deck_id) == []


def test_another_format_keeps_the_mark_but_ignores_it(client, suki):
    deck_id = _deck(suki, commanders=["Aang, the Last Airbender"], format="modern")
    view = builder_view(client, deck_id)
    assert view["has_commander"] is False
    assert view["commanders"] == ["Aang, the Last Airbender"]
    assert not any("commander" in w.lower() for w in view["warnings"])
    assert view["groups"]["type"]["main"][0]["title"] != "Commander"
    # Back in Commander, the mark counts again.
    resp = client.get(f"/api/deck/{deck_id}/warnings?format=commander")
    assert any("Outside the color identity of Aang" in w for w in resp.get_json()["warnings"])


def _paste(client, deck_id, main, format="commander"):
    return client.post(
        "/update_deck",
        data={
            "deck_id": deck_id,
            "name": "Suki Deck",
            "format": format,
            "main_deck_text": main,
            "sideboard_text": "",
        },
    )


def test_a_pasted_commander_section_marks_its_cards(client, suki, db):
    deck_id = _deck(suki)
    text = (
        "// Suki Deck\n\n// Commander\n1 Toph, the Blind Bandit\n1 Aang, the Last Airbender\n\n"
        "// Main deck\n1 Suki, Kyoshi Warrior\n1 Shared Roots\n48 Forest"
    )
    assert _paste(client, deck_id, text).status_code == 200
    assert _marks(db, deck_id) == ["Toph, the Blind Bandit", "Aang, the Last Airbender"]
    names = {r["card_name"] for r in db.execute("SELECT card_name FROM deck_cards")}
    assert "Commander" not in names and "Main deck" not in names


def test_without_a_section_the_first_card_is_the_commander_when_it_can_be(client, suki, db):
    deck_id = _deck(suki)
    _paste(client, deck_id, "1 Suki, Kyoshi Warrior\n1 Aang, the Last Airbender\n48 Forest")
    assert _marks(db, deck_id) == ["Suki, Kyoshi Warrior"]

    _paste(client, deck_id, "48 Forest\n1 Suki, Kyoshi Warrior")
    assert _marks(db, deck_id) == []
    assert "No commander chosen" in builder_view(client, deck_id)["warnings"]


def test_a_draft_keeps_its_commanders_through_changes_and_save(client, suki, db):
    paste = {"main_deck_text": "1 Suki, Kyoshi Warrior\n1 Shared Roots", "sideboard_text": ""}
    draft = client.post(
        "/api/deck/draft_view", json={"format": "commander", "paste": paste}
    ).get_json()
    assert draft["commanders"] == ["Suki, Kyoshi Warrior"]

    marked = client.post(
        "/api/deck/draft_view",
        json={
            "format": "commander",
            "cards": draft["cards"],
            "commanders": draft["commanders"],
            "commander": {"name": "Suki, Kyoshi Warrior", "commander": False},
        },
    ).get_json()
    assert marked["commanders"] == []
    assert "No commander chosen" in marked["view"]["warnings"]

    refused = client.post(
        "/api/deck/draft_view",
        json={"cards": draft["cards"], "commander": {"name": "Forest"}},
    )
    assert refused.status_code == 400

    saved = client.post(
        "/api/deck/save_draft",
        json={"format": "commander", "cards": draft["cards"], "commanders": draft["commanders"]},
    ).get_json()
    assert _marks(db, saved["deck_id"]) == ["Suki, Kyoshi Warrior"]
    assert saved["view"]["commanders"] == ["Suki, Kyoshi Warrior"]
