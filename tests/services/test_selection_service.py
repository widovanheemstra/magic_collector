"""Selection service: preview, add, delete and binder membership on the throwaway database."""

import pytest
from conftest import TEST_USER_ID

from magic_collector.services import collection, selection
from magic_collector.services.errors import ServiceError

OWNER = TEST_USER_ID


def test_options_list_custom_binders_and_decks(session, sample_data):
    opts = selection.options(session, owner=OWNER)
    assert [b.name for b in opts.binders] == ["Favorites"]
    assert len(opts.decks) == 1


def test_preview_shows_before_and_after(session, sample_data):
    ember = sample_data.card_ids["ember"]
    preview = selection.preview_add(session, [ember], owner=OWNER)
    assert preview.count == 1
    assert (preview.items[0].before, preview.items[0].after) == (3, 4)


def test_add_to_collection_adds_one_non_foil_copy(session, sample_data):
    tide = sample_data.card_ids["tide"]
    before = collection.get_quantities(session, tide, owner=OWNER)[0]
    result = selection.add_to_collection(session, [tide, "unknown-id"], owner=OWNER)
    assert result.added == 1
    assert collection.get_quantities(session, tide, owner=OWNER)[0] == before + 1


def test_delete_requires_owned_cards(session, seed):
    seed.set("tst")
    card = seed.card("Unowned")
    with pytest.raises(ServiceError):
        selection.delete_from_collection(session, [card], owner=OWNER)


def test_delete_removes_owned_cards_completely(session, sample_data):
    ember = sample_data.card_ids["ember"]
    assert selection.delete_from_collection(session, [ember], owner=OWNER).removed == 1
    assert collection.get_quantities(session, ember, owner=OWNER) == (0, 0)


def test_add_to_binder_needs_a_target_and_owned_cards(session, sample_data):
    ember = sample_data.card_ids["ember"]
    with pytest.raises(ServiceError):
        selection.add_to_binder(session, [ember], new_name="", binder_id=None, owner=OWNER)
    with pytest.raises(ServiceError):
        selection.add_to_binder(
            session, [ember], new_name="", binder_id=sample_data.my_collection_id, owner=OWNER
        )


def test_add_to_binder_can_create_a_binder(session, sample_data):
    ember = sample_data.card_ids["ember"]
    result = selection.add_to_binder(
        session, [ember], new_name="Fresh", binder_id=None, owner=OWNER
    )
    assert result.binder_id is not None and result.added == 1


def test_export_lines_name_each_card(session, sample_data):
    text = selection.export_lines(session, [sample_data.card_ids["ember"]])
    assert "Ember Bolt" in text
