from itertools import combinations

import pytest

from magic_collector.domain.perspectives import (
    PERSPECTIVES,
    WUBRG,
    color_key,
    color_name,
    color_order,
    color_symbols,
    is_basic_land,
    main_types,
    perspective_or_default,
    rarity_label,
    rarity_order,
    rarity_tier,
    type_order,
)


def test_perspective_falls_back_to_set():
    for name in PERSPECTIVES:
        assert perspective_or_default(name) == name
    assert perspective_or_default(None) == "set"
    assert perspective_or_default("price") == "set"


@pytest.mark.parametrize(
    ("type_line", "basic"),
    [
        ("Basic Land — Forest", True),
        ("Basic Snow Land — Island", True),
        ("Basic Land", True),  # Wastes
        ("Land", False),
        ("Legendary Land", False),
        ("Snow Land — Forest Island", False),
        ("Creature — Elf // Basic Land — Forest", False),  # only the front face counts
        (None, False),
        ("", False),
    ],
)
def test_is_basic_land(type_line, basic):
    assert is_basic_land(type_line) is basic


def test_rarity_tier_takes_basic_lands_out_of_common():
    assert rarity_tier("common", "Basic Land — Plains") == "land"
    assert rarity_tier("common", "Instant") == "common"
    assert rarity_tier("Rare", "Land") == "rare"
    assert rarity_tier(None, "Creature") == ""


def test_rarity_order_and_labels():
    tiers = ["land", "bonus", "mythic", "common", "", "special", "rare", "uncommon"]
    assert sorted(tiers, key=rarity_order) == [
        "common",
        "uncommon",
        "rare",
        "mythic",
        "special",
        "bonus",
        "land",
        "",
    ]
    assert rarity_label("mythic") == "Mythic"
    assert rarity_label("land") == "Land"
    assert rarity_label("") == "Unknown"


@pytest.mark.parametrize(
    ("type_line", "types"),
    [
        ("Instant", ["Instant"]),
        ("Artifact Creature — Golem", ["Artifact", "Creature"]),
        ("Legendary Enchantment Creature — God", ["Creature", "Enchantment"]),
        ("Basic Snow Land — Forest", ["Land"]),
        ("Tribal Instant — Elf", ["Instant", "Kindred"]),
        ("Kindred Sorcery — Goblin", ["Kindred", "Sorcery"]),
        ("Creature — Human // Land", ["Creature", "Land"]),
        ("Legendary Planeswalker — Jace", ["Planeswalker"]),
        ("Battle — Siege", ["Battle"]),
        ("Conspiracy", ["Other"]),
        ("Dungeon", ["Other"]),
        (None, ["Other"]),
        # A subtype that spells a type word does not count.
        ("Creature — Land Spirit", ["Creature"]),
    ],
)
def test_main_types(type_line, types):
    assert main_types(type_line) == types


def test_type_order_is_alphabetical_with_other_last():
    names = ["Other", "Sorcery", "Artifact", "Land", "Creature"]
    assert sorted(names, key=type_order) == ["Artifact", "Creature", "Land", "Sorcery", "Other"]


def test_color_key_is_wubrg_ordered():
    assert color_key(["U", "W"]) == "WU"
    assert color_key(["g", "r", "b"]) == "BRG"
    assert color_key([]) == ""
    assert color_key(None) == ""
    assert color_key(["C", "X", "W"]) == "W"


def test_every_combination_has_a_name():
    keys = [""] + ["".join(c) for n in range(1, 6) for c in combinations(WUBRG, n)]
    assert len(keys) == 32
    names = [color_name(key) for key in keys]
    assert len(set(names)) == 32
    assert color_name("") == "Colorless"
    assert color_name("W") == "White"
    assert color_name("WU") == "Azorius"
    assert color_name("WUB") == "Esper"
    assert color_name("UBRG") == "Four-color (no W)"
    assert color_name("WUBR") == "Four-color (no G)"
    assert color_name("WUBRG") == "Five-color"


def test_color_order_by_count_then_wubrg():
    keys = ["WUBRG", "UB", "G", "", "WU", "BRG", "W", "RG", "WG"]
    assert sorted(keys, key=color_order) == ["", "W", "G", "WU", "WG", "UB", "RG", "BRG", "WUBRG"]


def test_color_symbols():
    assert color_symbols("WU") == "{W}{U}"
    assert color_symbols("") == "{C}"
