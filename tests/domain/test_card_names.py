from magic_collector.domain.card_names import normalize_card_faces, normalize_card_name


def test_strips_arena_prefix_from_each_face():
    assert normalize_card_name("A-Sorin") == "Sorin"
    assert normalize_card_name("A-Front // A-Back") == "Front // Back"
    assert normalize_card_name("Plain") == "Plain"
    assert normalize_card_name("") == ""
    assert normalize_card_name(None) is None


def test_normalize_faces_copies_and_normalizes_names():
    faces = [{"name": "A-Front", "x": 1}, {"mana_cost": "{R}"}]
    out = normalize_card_faces(faces)
    assert out == [{"name": "Front", "x": 1}, {"mana_cost": "{R}"}]
    assert faces[0]["name"] == "A-Front"
    assert normalize_card_faces(None) == []
