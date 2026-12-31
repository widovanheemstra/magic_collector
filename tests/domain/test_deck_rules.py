import json

from magic_collector.domain.deck_rules import (
    MAX_ROW_QUANTITY,
    apply_card_change,
    build_card_info,
    build_deck_rows,
    clean_deck_lines,
    color_letters_from_identities,
    deck_curve,
    deck_value,
    deck_warnings,
    format_display_name,
    format_expectation,
    group_deck_rows,
    is_legendary_creature,
    line_value,
    merge_deck_entries,
    order_formats,
)


def _row(name, quantity=1, **extra):
    return {"name": name, "quantity": quantity, "type_line": "Creature", **extra}


def test_order_formats_known_first_then_alphabetical():
    assert order_formats({"zzz", "modern", "standard", "aaa"}) == [
        "standard",
        "modern",
        "aaa",
        "zzz",
    ]


def test_format_display_name_and_expectation():
    assert format_display_name("old_school") == "Old School"
    assert format_expectation("commander") == ("exact", 100)
    assert format_expectation("modern") == ("min", 60)
    assert format_expectation("draft") == ("min", 40)
    assert format_expectation("nonsense") is None


def test_is_legendary_creature():
    assert is_legendary_creature("Legendary Creature — Elf")
    assert not is_legendary_creature("Legendary Artifact")
    assert not is_legendary_creature(None)


def test_build_card_info_merges_printings():
    info = build_card_info(
        [
            ("Bolt", json.dumps({"modern": "legal"}), json.dumps(["R"]), "Instant"),
            ("Bolt", json.dumps({"pauper": "banned"}), None, None),
        ]
    )
    assert info["Bolt"]["legalities"] == {"modern": "legal", "pauper": "banned"}
    assert info["Bolt"]["color_identity"] == ["R"]
    assert info["Bolt"]["type_line"] == "Instant"


def test_warnings_empty_without_format():
    assert deck_warnings(None, [_row("Bolt")], [], {}) == []
    assert deck_warnings("  ", [_row("Bolt")], [], {}) == []


def test_warnings_banned_and_size():
    info = build_card_info([("Bolt", json.dumps({"modern": "banned"}), None, "Instant")])
    warnings = deck_warnings("modern", [_row("Bolt", 4)], [], info)
    assert warnings == [
        "Banned in Modern: Bolt",
        "Modern decks need at least 60 cards (this deck has 4).",
    ]


def test_warnings_exact_size_format():
    assert deck_warnings("brawl", [_row("Island", 59)], [], {}) == [
        "Brawl decks need exactly 60 cards (this deck has 59)."
    ]


def test_commander_colour_identity_warning():
    info = build_card_info(
        [
            ("Boss", "{}", json.dumps(["R"]), "Legendary Creature — Goblin"),
            ("Splash", "{}", json.dumps(["U"]), "Instant"),
        ]
    )
    warnings = deck_warnings("commander", [_row("Boss"), _row("Splash", 99)], [], info)
    assert warnings == ["Outside the commander's color identity (R): Splash"]


def test_group_by_type_orders_known_types_first():
    rows = [
        {"name": "Forest", "type_line": "Basic Land"},
        {"name": "Bear", "type_line": "Creature — Bear"},
        {"name": "Odd", "type_line": None},
    ]
    titles = [g["title"] for g in group_deck_rows(rows)]
    assert titles == ["Creatures", "Basics", "Unknowns"]


def test_group_by_color_puts_missing_cards_in_unknown():
    rows = [
        {"name": "Bolt", "colors": ["R"]},
        {"name": "Gold", "colors": ["W", "U"]},
        {"name": "Rock", "colors": []},
        {"name": "Ghost", "colors": [], "missing": True},
    ]
    titles = [g["title"] for g in group_deck_rows(rows, "color")]
    assert titles == ["Red", "Multicoloured", "Colourless", "Unknown"]


def test_group_by_cmc_buckets_seven_plus():
    rows = [{"name": "A", "cmc": 2}, {"name": "B", "cmc": 9}, {"name": "C", "missing": True}]
    titles = [g["title"] for g in group_deck_rows(rows, "cmc")]
    assert titles == ["Mana value 2", "Mana value 7+", "Unknown"]


def test_group_by_name_uses_hash_for_non_letters():
    rows = [{"name": "banana"}, {"name": "1996 World"}]
    assert [g["title"] for g in group_deck_rows(rows, "name")] == ["B", "#"]


def test_color_letters_from_identities_are_wubrg_ordered():
    assert color_letters_from_identities([json.dumps(["G"]), json.dumps(["W", "R"]), None]) == "WRG"
    assert color_letters_from_identities([]) == ""


def test_deck_curve_ignores_sideboard_and_scales_to_the_tallest_bar():
    rows = [
        {"cmc": 1, "quantity": 4, "is_sideboard": 0},
        {"cmc": 3, "quantity": 2, "is_sideboard": 0},
        {"cmc": 8, "quantity": 1, "is_sideboard": 0},
        {"cmc": 2, "quantity": 9, "is_sideboard": 1},
    ]
    assert deck_curve(rows) == [
        {"label": "1", "count": 4, "pct": 100},
        {"label": "3", "count": 2, "pct": 50},
        {"label": "7+", "count": 1, "pct": 25},
    ]
    assert deck_curve([]) == []


def test_line_value_is_price_times_copies_and_zero_without_a_price():
    assert line_value(1.5, 4) == 6.0
    assert line_value(None, 4) == 0.0


def test_deck_value_skips_unpriced_cards():
    assert deck_value([("Bolt", 4), ("Ghost", 2)], {"Bolt": 1.5, "Ghost": None}) == 6.0


def test_merge_deck_entries_normalizes_names_and_sums_per_zone():
    entries = [("A-Bolt", 2, 0), ("Bolt", 1, 0), ("Bolt", 3, 1)]
    assert merge_deck_entries(entries) == [("Bolt", 3, False), ("Bolt", 3, True)]


def test_build_deck_rows_marks_unknown_cards_and_ownership():
    best = {
        "Bolt": {
            "type_line": "Instant",
            "mana_cost": "{R}",
            "cmc": 1,
            "price": 1.0,
            "image": "u",
            "colors": ["R"],
        }
    }
    rows = build_deck_rows([("Bolt", 4, False), ("Ghost", 1, True)], best, {"Bolt": 4}, {"Bolt"})
    bolt, ghost = rows
    assert bolt["fully_owned"] and not bolt["missing"] and bolt["in_collection"] == 4
    assert ghost["missing"] and not ghost["fully_owned"]
    assert ghost["type_line"] == "Unknown" and ghost["is_sideboard"] is True


# --- apply_card_change: one row change on a draft's lines (same rule as a saved deck) ---------


def test_a_change_sets_the_rows_quantity_and_keeps_the_order():
    lines = [("Bolt", 4, False), ("Guard", 1, True)]
    assert apply_card_change(lines, "Bolt", 2, False, move=False) == [
        ("Bolt", 2, False),
        ("Guard", 1, True),
    ]


def test_a_new_card_gets_a_row_at_the_end():
    assert apply_card_change([("Bolt", 4, False)], "Guard", 1, True, move=False) == [
        ("Bolt", 4, False),
        ("Guard", 1, True),
    ]


def test_quantity_zero_removes_the_row():
    assert apply_card_change([("Bolt", 4, False)], "Bolt", 0, False, move=False) == []


def test_a_move_sets_the_destination_and_drops_the_source():
    lines = [("Bolt", 4, False), ("Bolt", 1, True)]
    assert apply_card_change(lines, "Bolt", 4, True, move=True) == [("Bolt", 4, True)]


def test_names_are_normalized_and_merged_before_the_change():
    lines = [("A-Bolt", 1, False), ("Bolt", 2, False)]
    assert apply_card_change(lines, "A-Bolt", 5, False, move=False) == [("Bolt", 5, False)]


def test_clean_deck_lines_normalizes_merges_and_drops_lines_without_copies():
    lines = [("A-Bolt", 1, False), ("Bolt", 2, False), ("Guard", 0, True), ("", 3, False)]
    assert clean_deck_lines(lines) == [("Bolt", 3, False)]


def test_an_add_puts_copies_on_top_of_the_row():
    # Ticket 06, owner decision on checklist 3.4: "+ Main" adds one copy.
    lines = [("Bolt", 4, False)]
    assert apply_card_change(lines, "Bolt", 1, False, move=False, add=True) == [("Bolt", 5, False)]


def test_an_add_of_a_new_card_starts_its_row():
    assert apply_card_change([("Bolt", 4, False)], "Guard", 1, True, move=False, add=True) == [
        ("Bolt", 4, False),
        ("Guard", 1, True),
    ]


def test_an_add_of_no_copies_changes_nothing():
    lines = [("Bolt", 4, False)]
    assert apply_card_change(lines, "Bolt", 0, False, move=False, add=True) == [("Bolt", 4, False)]
    assert apply_card_change(lines, "Bolt", -2, False, move=False, add=True) == [("Bolt", 4, False)]
    assert apply_card_change(lines, "Guard", 0, False, move=False, add=True) == [("Bolt", 4, False)]


def test_an_add_stops_at_the_row_limit():
    lines = [("Bolt", MAX_ROW_QUANTITY - 1, False)]
    assert apply_card_change(lines, "Bolt", 5, False, move=False, add=True) == [
        ("Bolt", MAX_ROW_QUANTITY, False)
    ]
