"""Collection service: the pool, binders as views, and the rules that keep them honest."""

import pytest
from conftest import TEST_USER_ID

from magic_collector import db as db_module
from magic_collector.schemas.requests import BulkAddItem
from magic_collector.services import bulk_add, collection, price_refresh
from magic_collector.services.collection import BinderError

OWNER = TEST_USER_ID


def _quantity(db, card_id, is_foil):
    row = db.execute(
        "SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = ?",
        (card_id, int(is_foil)),
    ).fetchone()
    return row[0] if row else None


def test_add_to_pool_keeps_one_row_per_finish_and_adds_up(session, db, sample_data):
    ember = sample_data.card_ids["ember"]
    with db_module.unit_of_work() as s:
        collection.add_to_pool(s, ember, 2, is_foil=False, owner=OWNER)
        collection.add_to_pool(s, ember, 1, is_foil=True, owner=OWNER)

    assert _quantity(db, ember, False) == 5  # 3 seeded + 2
    assert _quantity(db, ember, True) == 2  # 1 seeded + 1
    assert collection.get_quantities(session, ember, owner=OWNER) == (5, 2)


def test_add_to_pool_with_binder_records_membership_not_a_second_copy(session, db, sample_data):
    steel = sample_data.card_ids["steel"]
    favorites = sample_data.binder_ids["favorites"]
    with db_module.unit_of_work() as s:
        collection.add_to_pool(s, steel, 1, group_id=favorites, owner=OWNER)

    assert _quantity(db, steel, False) == 2
    members = db.execute("SELECT card_id FROM binder_cards WHERE group_id = ?", (favorites,))
    assert steel in [r[0] for r in members]


def test_add_to_pool_with_my_collection_adds_no_membership(session, db, sample_data):
    tide = sample_data.card_ids["tide"]
    before = db.execute("SELECT COUNT(*) FROM binder_cards").fetchone()[0]
    with db_module.unit_of_work() as s:
        collection.add_to_pool(s, tide, 1, group_id=sample_data.my_collection_id, owner=OWNER)
    assert db.execute("SELECT COUNT(*) FROM binder_cards").fetchone()[0] == before


def test_set_quantity_zero_removes_that_finish_only(session, db, sample_data):
    ember = sample_data.card_ids["ember"]
    with db_module.unit_of_work() as s:
        assert collection.set_quantity(s, ember, 0, is_foil=True, owner=OWNER) == 0
    assert _quantity(db, ember, True) is None
    assert _quantity(db, ember, False) == 3


def test_removing_the_last_copy_removes_binder_membership_too(session, db, sample_data):
    tide = sample_data.card_ids["tide"]  # 2 copies, member of Favorites
    with db_module.unit_of_work() as s:
        collection.set_quantity(s, tide, 0, owner=OWNER)
    assert (
        db.execute("SELECT COUNT(*) FROM binder_cards WHERE card_id = ?", (tide,)).fetchone()[0]
        == 0
    )


def test_ensure_minimum_never_inflates_repeats(session, db, sample_data):
    ember = sample_data.card_ids["ember"]
    with db_module.unit_of_work() as s:
        collection.ensure_minimum(s, ember, min_quantity=2, owner=OWNER)  # already 3
        collection.ensure_minimum(
            s, sample_data.card_ids["tide"], min_quantity=4, owner=OWNER
        )  # has 2
    assert _quantity(db, ember, False) == 3
    assert _quantity(db, sample_data.card_ids["tide"], False) == 4


def test_ensure_in_pool_adds_only_when_absent(session, db, sample_data):
    ember = sample_data.card_ids["ember"]
    with db_module.unit_of_work() as s:
        assert collection.ensure_in_pool(s, ember, owner=OWNER) is False
        assert collection.ensure_in_pool(s, ember, is_foil=False, owner=OWNER) is False
    assert _quantity(db, ember, False) == 3


def test_a_failed_multi_step_write_rolls_back_as_one(session, db, sample_data):
    ember = sample_data.card_ids["ember"]
    with pytest.raises(RuntimeError), db_module.unit_of_work() as s:
        collection.add_to_pool(s, ember, 10, owner=OWNER)
        raise RuntimeError("boom")
    assert _quantity(db, ember, False) == 3


def test_deleting_my_collection_is_refused(session, sample_data):
    with pytest.raises(BinderError, match="cannot be deleted"):
        collection.delete_binder(session, sample_data.my_collection_id, owner=OWNER)


def test_deleting_a_binder_keeps_pool_quantities(session, db, sample_data):
    tide = sample_data.card_ids["tide"]
    with db_module.unit_of_work() as s:
        collection.delete_binder(s, sample_data.binder_ids["favorites"], owner=OWNER)
    assert _quantity(db, tide, False) == 2
    assert db.execute("SELECT COUNT(*) FROM binder_cards").fetchone()[0] == 0


def test_picking_a_card_you_do_not_own_is_refused(session, sample_data):
    with pytest.raises(BinderError, match="not in My Collection"):
        collection.pick_card_into_binder(
            session,
            sample_data.binder_ids["favorites"],
            sample_data.card_ids["steel"] + "-x",
            owner=OWNER,
        )


def test_make_deck_from_binder_outcomes(session, db, sample_data):
    with db_module.unit_of_work() as s:
        missing = collection.make_deck_from_binder(s, 99999, owner=OWNER)
        empty = collection.make_deck_from_binder(
            s, sample_data.binder_ids["favorites"] + 1000, owner=OWNER
        )
        created = collection.make_deck_from_binder(
            s, sample_data.binder_ids["favorites"], owner=OWNER
        )
    assert missing.outcome == "missing" and empty.outcome == "missing"
    assert created.outcome == "created"
    cards = db.execute(
        "SELECT card_name, quantity FROM deck_cards WHERE deck_id = ?", (created.deck_id,)
    ).fetchall()
    assert [tuple(r) for r in cards] == [("Tide Caller", 2)]


def test_bulk_add_skips_invalid_items_and_rejects_an_unknown_binder(session, db, sample_data):
    ember = sample_data.card_ids["ember"]
    items = [
        BulkAddItem(card_id=ember, quantity=2),
        BulkAddItem(card_id=None, quantity=1),
        BulkAddItem(card_id=ember, quantity=0),
    ]
    with db_module.unit_of_work() as s:
        assert bulk_add.bulk_add(s, sample_data.binder_ids["favorites"], items, owner=OWNER) == 1
    assert _quantity(db, ember, False) == 5
    with pytest.raises(BinderError) as error:
        bulk_add.bulk_add(session, 99999, items, owner=OWNER)
    assert error.value.status == 404


def test_resolve_lines_matches_names_and_falls_back_to_another_printing(session, sample_data):
    result = bulk_add.resolve_lines(
        session, ["2 Ember Bolt", "1 Ember Bolt (zzz) 9", "1 No Such Card"], force_foil=True
    )
    ok = [r for r in result.rows if r.ok]
    assert [r.name for r in ok] == ["Ember Bolt", "Ember Bolt"]
    assert ok[1].note and "not found locally" in ok[1].note
    assert all(r.is_foil for r in result.rows)
    assert result.total == 3
    assert [r.message for r in result.rows if not r.ok] == ["Not found"]


def test_price_refresh_plan_skips_cards_refreshed_within_24_hours(session, db, sample_data):
    from magic_collector.domain.pricing import utc_now_iso

    db.execute(
        "UPDATE cards SET prices_updated_at = ? WHERE id = ?",
        (utc_now_iso(), sample_data.card_ids["ember"]),
    )
    db.commit()
    plan = price_refresh.plan_refresh(session, owner=OWNER)
    assert plan.skipped == 1
    assert sample_data.card_ids["ember"] not in plan.card_ids
    assert set(plan.card_ids) == {sample_data.card_ids["tide"], sample_data.card_ids["steel"]}


def test_price_refresh_with_nothing_owned_reports_it(session):
    plan = price_refresh.plan_refresh(session, owner=OWNER)
    lines = list(price_refresh.refresh_events(session, plan))
    assert len(lines) == 1
    assert "No cards in collection to update" in lines[0]
