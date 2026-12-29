"""Catalog service: browsing sets and cards, lookups, adding a whole set."""

from conftest import TEST_USER_ID

from magic_collector import db as db_module
from magic_collector.services import catalog

OWNER = TEST_USER_ID


def test_set_cards_sorts_and_filters_owned(session, sample_data):
    by_name = catalog.set_cards(session, "tst", "USD", "name", owned_only=False, owner=OWNER)
    assert [c["name"] for c in by_name["cards"]] == ["Ember Bolt", "Steel Guardian"]

    by_price = catalog.set_cards(session, "tst", "USD", "price", owned_only=False, owner=OWNER)
    assert [c["name"] for c in by_price["cards"]] == ["Steel Guardian", "Ember Bolt"]

    owned = catalog.set_cards(session, "tst", "USD", "bogus", owned_only=True, owner=OWNER)
    assert owned["sort_mode"] == "collector"
    assert owned["total_owned"] == 5  # 3 + 1 foil Ember Bolt, 1 Steel Guardian


def test_set_cards_of_an_unknown_set_is_none(session, sample_data):
    assert (
        catalog.set_cards(session, "nope", "USD", "collector", owned_only=False, owner=OWNER)
        is None
    )


def test_card_names_needs_two_characters_and_caps_at_eight(session, seed):
    seed.set("tst")
    for i in range(10):
        seed.card(f"Zap {i}")
    assert catalog.card_names(session, "z") == []
    names = catalog.card_names(session, "za")
    assert len(names) == catalog.AUTOCOMPLETE_LIMIT
    assert names == sorted(names)


def test_card_names_treats_like_wildcards_as_text(session, seed):
    seed.set("tst")
    seed.card("Percent 100")
    assert catalog.card_names(session, "%%") == []


def test_card_by_name_prefers_a_printing_with_images(session, seed):
    seed.set("tst")
    seed.set("xyz")
    seed.card("Twin", set_code="tst", image_uris="")
    seed.card("Twin", set_code="xyz", image_uris={"normal": "https://img/x.jpg"})
    card = catalog.card_by_name(session, "Twin")
    assert card is not None and card.set_code == "xyz"
    assert catalog.card_by_name(session, "Missing") is None


def test_card_detail_reports_formats_decks_and_owned_state(session, seed, sample_data):
    ember = sample_data.card_ids["ember"]
    seed_card_legal = session.connection().exec_driver_sql(
        "UPDATE cards SET legalities = ? WHERE id = ?",
        ('{"standard": "legal", "modern": "not_legal", "commander": "banned"}', ember),
    )
    assert seed_card_legal.rowcount == 1
    session.commit()

    detail = catalog.card_detail(session, ember, "USD", owner=OWNER)

    assert detail is not None
    assert (detail.non_foil_qty, detail.foil_qty) == (3, 1)
    assert detail.legal_formats == ["standard"]
    assert detail.non_legal_formats == [("modern", "not_legal"), ("commander", "banned")]
    assert [g["group_name"] for g in detail.groups_owned] == ["My Collection"]
    assert [b["name"] for b in detail.binder_picks] == ["Favorites"]
    deck = detail.decks_used[0]
    assert (deck["name"], deck["main"], deck["owned"], deck["owned_total"]) == (
        "Test Burn",
        4,
        4,
        4,
    )
    assert detail.scryfall_uri == "https://scryfall.com/cards/tst/1"
    assert catalog.card_detail(session, "nope", "USD", owner=OWNER) is None


def test_add_set_to_collection_is_idempotent_and_uses_the_sets_finish(session, db, seed):
    seed.set("fo", "Foil Only Set", foil_only=1)
    first = seed.card("Shiny One", set_code="fo")
    seed.card("Shiny Two", set_code="fo")

    with db_module.unit_of_work() as s:
        result = catalog.add_set_to_collection(s, "fo", owner=OWNER)
    assert (result.success, result.added, result.already_present) == (True, 2, 0)
    rows = db.execute("SELECT card_id, is_foil, quantity FROM user_collection").fetchall()
    assert len(rows) == 2 and all(r["is_foil"] == 1 and r["quantity"] == 1 for r in rows)

    with db_module.unit_of_work() as s:
        again = catalog.add_set_to_collection(s, "fo", owner=OWNER)
    assert (again.added, again.already_present) == (0, 2)
    assert first in [r["card_id"] for r in db.execute("SELECT card_id FROM user_collection")]


def test_add_set_to_collection_reports_an_unknown_set(session):
    result = catalog.add_set_to_collection(session, "nope", owner=OWNER)
    assert result.success is False and "not found" in result.message
