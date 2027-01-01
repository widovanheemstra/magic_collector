import json

import pytest

from magic_collector.domain.deck_rules import (
    MAX_ROW_QUANTITY,
    CommanderRefused,
    apply_card_change,
    build_card_info,
    build_deck_rows,
    clean_deck_lines,
    color_letters_from_identities,
    deck_checks,
    deck_curve,
    deck_ownership,
    deck_preview,
    deck_value,
    deck_warnings,
    format_display_name,
    format_expectation,
    group_deck_rows,
    is_legal_commander,
    line_value,
    marked_commanders,
    merge_deck_entries,
    order_formats,
    pasted_commanders,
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
    assert format_display_name("paupercommander") == "Pauper Commander"
    assert format_expectation("commander") == ("exact", 100)
    assert format_expectation("duel") == ("exact", 100)  # Duel Commander
    assert format_expectation("modern") == ("min", 60)
    assert format_expectation("draft") == ("min", 40)
    assert format_expectation("nonsense") is None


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
        "Brawl decks need exactly 60 cards (this deck has 59).",
        "No commander chosen",
    ]


def _info(*cards):
    """build_card_info rows: (name, identity, type line[, oracle text, rarity])."""
    return build_card_info(
        [
            (name, "{}", json.dumps(identity), type_line, *rest)
            for name, identity, type_line, *rest in cards
        ]
    )


# The reported deck (deck-builder-fixes 02): its commander is Suki (GW), and the
# list also holds Aang (W) and Toph (G), other legendary creatures.
SUKI_DECK = _info(
    ("Aang, the Last Airbender", ["W"], "Legendary Creature — Human Avatar Ally"),
    ("Suki, Kyoshi Warrior", ["G", "W"], "Legendary Creature — Human Warrior Ally"),
    ("Toph, the Blind Bandit", ["G"], "Legendary Creature — Human Warrior Ally"),
    ("Shared Roots", ["G"], "Sorcery"),
    ("Forest", [], "Basic Land — Forest"),
)
SUKI_MAIN = [
    _row("Aang, the Last Airbender"),
    _row("Forest", 16),
    _row("Shared Roots"),
    _row("Suki, Kyoshi Warrior"),
    _row("Toph, the Blind Bandit"),
]


def _identity_warnings(commanders, info=SUKI_DECK, main=SUKI_MAIN, fmt="commander"):
    return [w for w in deck_warnings(fmt, main, [], info, commanders) if "cards" not in w]


def test_the_marked_commander_sets_the_color_identity():
    assert _identity_warnings(["Suki, Kyoshi Warrior"]) == []


def test_a_mono_white_commander_flags_the_green_cards():
    assert _identity_warnings(["Aang, the Last Airbender"]) == [
        "Outside the color identity of Aang, the Last Airbender (W): "
        "Shared Roots, Suki, Kyoshi Warrior, Toph, the Blind Bandit"
    ]


def test_a_pair_of_commanders_joins_their_identities():
    assert _identity_warnings(["Aang, the Last Airbender", "Toph, the Blind Bandit"]) == []
    info = _info(
        ("Red One", ["R"], "Legendary Creature — Goblin"),
        ("Blue One", ["U"], "Legendary Creature — Merfolk"),
        ("Black Spell", ["B"], "Instant"),
    )
    main = [_row("Red One"), _row("Blue One"), _row("Black Spell")]
    assert _identity_warnings(["Red One", "Blue One"], info, main) == [
        "Outside the color identity of Red One + Blue One (UR): Black Spell"
    ]


def test_no_marked_commander_is_a_warning_and_nothing_is_guessed():
    assert _identity_warnings([]) == ["No commander chosen"]
    # A commander that left the main deck does not count.
    assert _identity_warnings(["Someone Else"]) == ["No commander chosen"]


def test_commander_warnings_only_in_commander_formats():
    warnings = deck_warnings("modern", SUKI_MAIN, [], SUKI_DECK, [])
    assert not any("commander" in w.lower() for w in warnings)
    for fmt in ("paupercommander", "predh", "brawl", "standardbrawl", "duel"):
        assert "No commander chosen" in deck_warnings(fmt, SUKI_MAIN, [], SUKI_DECK, [])


def test_an_illegal_commander_is_a_warning():
    assert _identity_warnings(["Shared Roots"])[0] == (
        "Shared Roots is not a legal commander in Commander"
    )


def test_pauper_commander_needs_an_uncommon_creature():
    info = _info(
        ("Haru, Hidden Talent", ["G"], "Legendary Creature — Human", "", "rare"),
        ("Common Elf", ["G"], "Creature — Elf", "", "common"),
        ("Common Elf", ["G"], "Creature — Elf", "", "uncommon"),
    )
    main = [_row("Haru, Hidden Talent"), _row("Common Elf")]
    assert _identity_warnings(["Haru, Hidden Talent"], info, main, "paupercommander") == [
        "Haru, Hidden Talent is not a legal commander in Pauper Commander "
        "(no uncommon printing found)"
    ]
    assert _identity_warnings(["Common Elf"], info, main, "paupercommander") == []


def test_is_legal_commander_per_format():
    def entry(type_line, text="", rarities=()):
        return {
            "legalities": {},
            "color_identity": [],
            "type_line": type_line,
            "oracle_text": text,
            "rarities": list(rarities),
        }

    walker = entry("Legendary Planeswalker — Teferi")
    assert not is_legal_commander("commander", walker, paired=False)
    assert is_legal_commander("brawl", walker, paired=False)
    assert is_legal_commander(
        "commander", entry("Legendary Planeswalker", "Teferi can be your commander."), paired=False
    )
    background = entry("Legendary Enchantment — Background")
    assert not is_legal_commander("commander", background, paired=False)
    assert is_legal_commander("commander", background, paired=True)
    # A double-faced card: the front face decides.
    assert is_legal_commander(
        "commander", entry("Legendary Creature — Human // Legendary Planeswalker"), paired=False
    )
    assert not is_legal_commander("commander", entry("Creature — Elf"), paired=False)


def test_pasted_commanders_from_a_section_or_the_first_card():
    lines = [
        {"name": "Suki, Kyoshi Warrior", "quantity": 1},
        {"name": "Shared Roots", "quantity": 1},
    ]
    assert pasted_commanders(lines, "commander", SUKI_DECK) == ["Suki, Kyoshi Warrior"]
    # Not a commander format: no first-card rule.
    assert pasted_commanders(lines, "modern", SUKI_DECK) == []
    # The first card cannot be a commander: none.
    assert pasted_commanders(lines[::-1], "commander", SUKI_DECK) == []
    marked = [
        {"name": "Toph, the Blind Bandit", "quantity": 1, "is_commander": True},
        {"name": "Aang, the Last Airbender", "quantity": 1, "is_commander": True},
        *lines,
    ]
    assert pasted_commanders(marked, "modern", SUKI_DECK) == [
        "Toph, the Blind Bandit",
        "Aang, the Last Airbender",
    ]


def test_build_card_info_keeps_rules_text_and_every_rarity():
    faces = json.dumps([{"oracle_text": "Front."}, {"oracle_text": "Back can be your commander."}])
    info = build_card_info(
        [
            ("Twin", "{}", "[]", "Legendary Creature", None, "rare", faces),
            ("Twin", "{}", "[]", "Legendary Creature", None, "Uncommon", faces),
            ("Twin", "{}", "[]", "Legendary Creature", None, "rare", faces),
        ]
    )
    assert info["Twin"]["rarities"] == ["rare", "uncommon"]
    assert "can be your commander" in info["Twin"]["oracle_text"]


def test_commander_rows_come_first_in_their_own_group():
    rows = [
        {"name": "Bear", "type_line": "Creature — Bear"},
        {"name": "Boss", "type_line": "Legendary Creature — Goblin"},
    ]
    groups = group_deck_rows(rows, "type", commanders={"Boss"})
    assert [(g["title"], [r["name"] for r in g["rows"]]) for g in groups] == [
        ("Commander", ["Boss"]),
        ("Creatures", ["Bear"]),
    ]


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


def test_deck_preview_is_the_image_of_the_card_with_most_copies():
    rows = [
        _row("Plain Card", 4, image=None),  # most copies, but no image: skipped
        _row("Painted Drake", 2, image="drake.jpg"),
        _row("Small Sprite", 1, image="sprite.jpg"),
    ]
    assert deck_preview(rows, "cover.jpg") == "drake.jpg"


def test_deck_preview_is_the_cover_card_when_the_cover_came_from_a_card():
    rows = [
        _row("Plain Card", 4, image="plain.jpg"),
        _row("Painted Drake", 2, image="drake.jpg"),
    ]
    assert deck_preview(rows, "drake-art.jpg", cover_card="Painted Drake") == "drake.jpg"


def test_deck_preview_ignores_a_cover_card_without_an_image_or_no_longer_in_the_deck():
    rows = [_row("Plain Card", 4, image="plain.jpg"), _row("Painted Drake", 2, image=None)]
    assert deck_preview(rows, "art.jpg", cover_card="Painted Drake") == "plain.jpg"
    assert deck_preview(rows, "art.jpg", cover_card="Gone Card") == "plain.jpg"


def test_deck_preview_falls_back_to_the_cover_when_no_row_has_an_image():
    assert deck_preview([_row("Plain Card", 4, image=None)], "cover.jpg") == "cover.jpg"
    assert deck_preview([], None) is None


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


# --- Ownership and checks (ticket 07, checklist 4.2 and 4.5 owner decision) -----------------


def _owned_row(name, quantity, owned, *, side=False, missing=False):
    return {
        "name": name,
        "quantity": quantity,
        "is_sideboard": side,
        "in_collection": owned,
        "missing": missing,
    }


def test_ownership_counts_owned_copies_per_name_across_both_zones():
    rows = [
        _owned_row("Bolt", 4, 4),
        _owned_row("Bolt", 2, 4, side=True),  # 6 copies needed, 4 owned
        _owned_row("Guard", 2, 3),
    ]
    own = deck_ownership(rows)
    assert (own["owned_copies"], own["total_copies"]) == (6, 8)
    assert own["pct"] == 75.0
    assert own["short"] == ["Bolt"] and own["not_found"] == []
    assert own["status"] == {"Bolt": "partial", "Guard": "owned"}


def test_ownership_names_unknown_cards_apart_and_counts_none_of_their_copies():
    rows = [_owned_row("Zzz", 2, 0, missing=True), _owned_row("Elf", 1, 0), _owned_row("Ox", 3, 1)]
    own = deck_ownership(rows)
    assert (own["owned_copies"], own["total_copies"]) == (1, 6)
    assert own["short"] == ["Elf", "Ox"]
    assert own["not_found"] == ["Zzz"]
    assert own["status"] == {"Zzz": "not_found", "Elf": "missing", "Ox": "partial"}


def test_an_empty_deck_is_fully_owned_with_no_progress():
    own = deck_ownership([])
    assert (own["owned_copies"], own["total_copies"], own["pct"]) == (0, 0, 0)
    assert own["short"] == [] and own["not_found"] == [] and own["status"] == {}


def test_checks_say_all_cards_owned_only_when_every_copy_is_owned():
    full = deck_ownership([_owned_row("Bolt", 4, 4)])
    assert deck_checks(full, unique=1, colors="R") == [
        "4 cards · 1 unique",
        "Colors: R",
        "All cards owned",
    ]
    partly = deck_ownership([_owned_row("Bolt", 4, 2), _owned_row("Zzz", 1, 0, missing=True)])
    assert deck_checks(partly, unique=2, colors="") == [
        "5 cards · 2 unique",
        "Colorless deck",
        "1 card short in your collection",
        "1 card not found",
    ]
    two = deck_ownership([_owned_row("Bolt", 4, 0), _owned_row("Elf", 1, 0)])
    assert deck_checks(two, unique=2, colors="RG")[1:] == [
        "Colors: R · G",
        "2 cards short in your collection",
    ]


def test_an_empty_deck_has_no_ownership_check():
    assert deck_checks(deck_ownership([]), unique=0, colors="") == [
        "0 cards · 0 unique",
        "Colorless deck",
    ]


def test_marking_commanders_keeps_to_two_main_deck_cards():
    main = {"A", "B", "C"}
    assert marked_commanders([], main, "A", True) == ["A"]
    assert marked_commanders(["A"], main, "B", True) == ["A", "B"]
    assert marked_commanders(["A", "B"], main, "A", False) == ["B"]
    assert marked_commanders(["A", "Gone"], main, "A", True) == ["A"]
    with pytest.raises(CommanderRefused, match="at most two commanders"):
        marked_commanders(["A", "B"], main, "C", True)
    with pytest.raises(CommanderRefused, match="not in the main deck"):
        marked_commanders([], main, "Side Card", True)
