from magic_collector.domain.decklist import parse_bulk_add_line, parse_decklist_text


def test_decklist_parses_quantities_and_default_quantity():
    text = "4 Lightning Bolt\n\n  Island  \n2 A-Sorin, Imperious Bloodlord"
    assert parse_decklist_text(text) == [
        {"name": "Lightning Bolt", "quantity": 4},
        {"name": "Island", "quantity": 1},
        {"name": "Sorin, Imperious Bloodlord", "quantity": 2},
    ]


def test_decklist_blank_text_is_empty():
    assert parse_decklist_text("  \n ") == []


def test_decklist_unicode_digit_is_part_of_the_name():
    assert parse_decklist_text("² Bolt") == [{"name": "² Bolt", "quantity": 1}]


def test_decklist_skips_comment_lines_like_an_exported_list():
    text = "// Test Burn\n\n// Main deck\n4 Ember Bolt\n\n// Sideboard\n1 Steel Guardian"
    assert parse_decklist_text(text) == [
        {"name": "Ember Bolt", "quantity": 4},
        {"name": "Steel Guardian", "quantity": 1},
    ]


def test_decklist_ignores_a_set_code_and_collector_number():
    assert parse_decklist_text("4 Ember Bolt (TST) 12\n2 Tide Caller (XYZ)") == [
        {"name": "Ember Bolt", "quantity": 4},
        {"name": "Tide Caller", "quantity": 2},
    ]
    # A name with words in brackets is a name, not a printing.
    assert parse_decklist_text("1 B.F.M. (Big Furry Monster)") == [
        {"name": "B.F.M. (Big Furry Monster)", "quantity": 1}
    ]


def test_bulk_line_full_syntax():
    assert parse_bulk_add_line("3 Lightning Bolt (m10) 146 *F*") == {
        "quantity": 3,
        "name_part": "Lightning Bolt",
        "set_code": "M10",
        "collector_number": "146",
        "is_foil": True,
    }


def test_bulk_line_name_only():
    assert parse_bulk_add_line("Island") == {
        "quantity": 1,
        "name_part": "Island",
        "set_code": None,
        "collector_number": None,
        "is_foil": False,
    }


def test_bulk_line_set_without_number():
    parsed = parse_bulk_add_line("Island (LEA)")
    assert parsed and parsed["set_code"] == "LEA" and parsed["collector_number"] is None


def test_bulk_line_skips_blank_comment_zero_quantity_and_nameless_lines():
    assert parse_bulk_add_line("") is None
    assert parse_bulk_add_line(None) is None
    assert parse_bulk_add_line("# a comment") is None
    assert parse_bulk_add_line("0 Island") is None
    assert parse_bulk_add_line("12345") is None


def test_decklist_marks_the_lines_of_a_commander_section():
    # The text the builder exports (tests/js/deck-builder/export.test.ts).
    text = "// Suki Deck\n\n// Commander\n1 Suki, Kyoshi Warrior\n\n// Main deck\n16 Forest"
    assert parse_decklist_text(text) == [
        {"name": "Suki, Kyoshi Warrior", "quantity": 1, "is_commander": True},
        {"name": "Forest", "quantity": 16},
    ]


def test_decklist_headers_are_never_card_names():
    text = "Commander:\nSuki, Kyoshi Warrior\nDeck\n1 Forest\nSideboard (1)\n1 Plains\nMAINBOARD\n1 Bear"
    assert parse_decklist_text(text) == [
        {"name": "Suki, Kyoshi Warrior", "quantity": 1, "is_commander": True},
        {"name": "Forest", "quantity": 1},
        {"name": "Plains", "quantity": 1},
        {"name": "Bear", "quantity": 1},
    ]
