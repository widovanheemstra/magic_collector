from magic_collector.domain.card_images import (
    card_id_from_image_url,
    card_image_uris,
    is_full_card_image,
)

UUID = "0123abcd-0123-4abc-8abc-0123456789ab"
FULL = f"https://cards.scryfall.io/large/front/0/1/{UUID}.jpg?1"
CROP = f"https://cards.scryfall.io/art_crop/front/0/1/{UUID}.jpg?1"


def test_card_id_from_image_url():
    assert card_id_from_image_url(FULL) == UUID
    assert card_id_from_image_url("https://example.com/a.jpg") is None
    assert card_id_from_image_url(None) is None


def test_full_image_is_not_an_art_crop():
    assert is_full_card_image(FULL)
    assert not is_full_card_image(CROP)
    assert not is_full_card_image(None)


def test_image_uris_fall_back_to_first_face():
    assert card_image_uris({"a": "1"}, [{"image_uris": {"b": "2"}}]) == {"a": "1"}
    assert card_image_uris(None, [{"image_uris": {"b": "2"}}]) == {"b": "2"}
    assert card_image_uris(None, None) == {}
