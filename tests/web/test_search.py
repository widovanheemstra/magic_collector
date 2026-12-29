import re

from magic_collector import legacy as app_module
from magic_collector.domain.search_text import normalize_search_text


def _seed_storm_captain(seed):
    return seed.card(
        "Storm Captain",
        set_code="tst",
        collector_number="9",
        type_line="Creature — Human Wizard",
        oracle_text="Flying",
        keywords=["Flying"],
        colors=["U", "R"],
        color_identity=["U", "R"],
    )


def test_search_finds_cards_by_name_or_text_via_sqlite(client, sample_data):
    resp = client.get("/search", query_string={"q": "Ember"})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Ember Bolt" in html
    assert "1 result · via SQLite" in html


def test_search_pagination_keeps_every_filter_parameter(client, seed, sample_data):
    # Pagination only renders past 60 results: seed 61 owned red common cards
    # matching every active filter.
    for i in range(61):
        card_id = seed.card(
            f"Ember Filler {i:02d}",
            set_code="tst",
            collector_number=str(i + 10),
            rarity="common",
            cmc=1,
            colors=["R"],
            color_identity=["R"],
            prices={"usd": "0.25", "eur": "0.20"},
        )
        seed.quantity(card_id, 1)

    resp = client.get(
        "/search",
        query_string={
            "q": "Ember",
            "set": "tst",
            "rarity": "common",
            "colors": "R",
            "cmc": "1",
            "price_min": "0.01",
            "price_max": "99",
            "owned": "1",
        },
    )

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # Query-only href carrying every active filter, in filters_qs order (Jinja
    # escapes & in expression output; browsers decode it back). spa-href.js
    # resolves it against /search so the user stays on the search page.
    assert (
        'href="?q=Ember&amp;set=tst&amp;rarity=common&amp;colors=R&amp;cmc=1'
        '&amp;price_min=0.01&amp;price_max=99&amp;owned=1&amp;page=2"'
    ) in html


def test_search_pagination_preserves_structured_fields_and_commander_mode(
    client, seed, sample_data
):
    for i in range(61):
        seed.card(
            f"Ember Filler {i:02d}",
            set_code="tst",
            collector_number=str(i + 10),
            rarity="common",
            cmc=1,
            type_line="Creature — Elemental",
            oracle_text="Vigilance. {T}: Add {R}.",
            colors=["R"],
            color_identity=["R"],
            prices={"usd": "0.25", "eur": "0.20"},
        )

    resp = client.get(
        "/search",
        query_string={
            "name": "Ember",
            "text": "{R}",
            "type": "Creature",
            "abilities": "Vigilance",
            "colors": "R",
            "color_mode": "commander",
            "page": "2",
        },
    )

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert (
        'href="?name=Ember&amp;text=%7BR%7D&amp;type=Creature&amp;abilities=Vigilance'
        '&amp;colors=R&amp;color_mode=commander&amp;page=1"'
    ) in html


def test_search_set_filter_matches_cards_in_that_set(client, sample_data):
    html = client.get("/search", query_string={"set": "tst"}).get_data(as_text=True)
    assert "Ember Bolt" in html
    assert "Steel Guardian" in html
    assert "Tide Caller" not in html
    assert "2 results · via SQLite" in html


def test_search_price_range_filters_on_stored_string_prices(client, sample_data):
    # sample_data: Ember Bolt $0.25, Tide Caller $1.50, Steel Guardian $3.00.
    cheap = client.get("/search", query_string={"price_max": "0.30"}).get_data(as_text=True)
    assert "Ember Bolt" in cheap
    assert "Tide Caller" not in cheap
    assert "Steel Guardian" not in cheap
    assert "1 result · via SQLite" in cheap

    mid = client.get(
        "/search",
        query_string={
            "price_min": "1.00",
            "price_max": "2.00",
        },
    ).get_data(as_text=True)
    assert "Tide Caller" in mid
    assert "Ember Bolt" not in mid
    assert "Steel Guardian" not in mid
    assert "1 result · via SQLite" in mid


def test_search_rarity_and_mana_value_filters_still_work(client, sample_data):
    rare = client.get("/search", query_string={"rarity": "rare"}).get_data(as_text=True)
    assert "Steel Guardian" in rare
    assert "Ember Bolt" not in rare
    assert "Tide Caller" not in rare
    assert "1 result · via SQLite" in rare

    cmc_two = client.get("/search", query_string={"cmc": "2"}).get_data(as_text=True)
    assert "Tide Caller" in cmc_two
    assert "Ember Bolt" not in cmc_two
    assert "Steel Guardian" not in cmc_two
    assert "1 result · via SQLite" in cmc_two


def test_rarity_is_a_visible_multi_select_checkbox_list(client, sample_data):
    html = client.get("/search").get_data(as_text=True)
    assert '<select name="rarity"' not in html
    for rarity in ("common", "uncommon", "rare", "mythic"):
        assert f'name="rarity" value="{rarity}"' in html

    multi = client.get(
        "/search",
        query_string=[
            ("rarity", "common"),
            ("rarity", "rare"),
        ],
    ).get_data(as_text=True)
    assert "Ember Bolt" in multi
    assert "Steel Guardian" in multi
    assert "Tide Caller" not in multi
    assert "2 results · via SQLite" in multi
    assert 'name="rarity" value="common" checked' in multi
    assert 'name="rarity" value="rare" checked' in multi
    assert 'name="rarity" value="mythic" checked' not in multi

    comma = client.get("/search", query_string={"rarity": "common,rare"}).get_data(as_text=True)
    assert "2 results · via SQLite" in comma


# --- Colors: pips, colorless, multi-select, exact vs Commander modes --------


def test_color_pips_are_multiselect_with_a_selected_state_and_colorless(client, sample_data):
    html = client.get(
        "/search",
        query_string=[
            ("colors", "R"),
            ("colors", "U"),
        ],
    ).get_data(as_text=True)
    assert 'name="colors" value="C"' in html
    assert 'name="colors" value="R" checked' in html
    assert 'name="colors" value="U" checked' in html
    # No pip is ever disabled: multi-select works at any time.
    assert 'name="colors" value="W" checked' not in html


def test_exact_color_mode_ands_all_selected_colors(client, seed, sample_data):
    _seed_storm_captain(seed)

    both = client.get(
        "/search",
        query_string=[
            ("colors", "R"),
            ("colors", "U"),
            ("color_mode", "exact"),
        ],
    ).get_data(as_text=True)
    assert "Storm Captain" in both
    assert "Ember Bolt" not in both
    assert "Tide Caller" not in both
    assert "Steel Guardian" not in both
    assert "1 result · via SQLite" in both

    red = client.get("/search", query_string={"colors": "R", "color_mode": "exact"}).get_data(
        as_text=True
    )
    # Exact/AND means "has every selected color": multicolor identities that
    # include R still match a single R selection.
    assert "Ember Bolt" in red
    assert "Storm Captain" in red
    assert "Tide Caller" not in red
    assert "Steel Guardian" not in red
    assert "2 results · via SQLite" in red


def test_commander_color_mode_accepts_identity_subset_of_selection(client, seed, sample_data):
    _seed_storm_captain(seed)

    red = client.get(
        "/search",
        query_string={
            "colors": "R",
            "color_mode": "commander",
        },
    ).get_data(as_text=True)
    # Ember is mono-red; Steel Guardian is colorless (empty identity fits any selection).
    assert "Ember Bolt" in red
    assert "Steel Guardian" in red
    assert "Tide Caller" not in red
    assert "Storm Captain" not in red
    assert "2 results · via SQLite" in red

    izzet = client.get(
        "/search",
        query_string={
            "colors": "U,R",
            "color_mode": "commander",
        },
    ).get_data(as_text=True)
    assert "Storm Captain" in izzet
    assert "Ember Bolt" in izzet
    assert "Tide Caller" in izzet
    assert "Steel Guardian" in izzet


def test_colorless_pip_matches_only_cards_with_empty_color_identity(client, sample_data):
    exact = client.get("/search", query_string={"colors": "C"}).get_data(as_text=True)
    assert "Steel Guardian" in exact
    assert "Ember Bolt" not in exact
    assert "Tide Caller" not in exact
    assert "1 result · via SQLite" in exact

    commander = client.get(
        "/search",
        query_string={
            "colors": "C",
            "color_mode": "commander",
        },
    ).get_data(as_text=True)
    assert "Steel Guardian" in commander
    assert "Ember Bolt" not in commander
    assert "Tide Caller" not in commander
    assert "1 result · via SQLite" in commander


def test_color_mode_toggle_is_a_switch_under_the_pips(client, sample_data):
    html = client.get("/search", query_string={"color_mode": "commander"}).get_data(as_text=True)
    assert 'role="switch"' in html
    assert 'name="color_mode" value="commander" checked' in html
    assert ">Exact<" in html
    assert ">Any<" in html
    assert "Commander colors" not in html
    assert html.index("mc-color-picker") < html.index("mc-switch")
    assert html.index("mc-color-group") < html.index("mc-color-picker") < html.index("mc-switch")

    exact = client.get("/search").get_data(as_text=True)
    assert 'name="color_mode" value="commander"' in exact
    assert 'name="color_mode" value="commander" checked' not in exact


# --- Owned filter, set list and multi-set picker ----------------------------


def test_owned_filter_is_first_and_limits_set_list_to_owned_sets(client, seed, sample_data):
    seed.set("zzz", "Unused Set")
    seed.card("Unused Card", set_code="zzz", collector_number="1")

    html = client.get("/search").get_data(as_text=True)
    assert html.index('name="owned"') < html.index("mc-set-picker")
    assert html.index('name="owned"') < html.index('name="set"')
    assert "mc-set-owned-group" in html
    assert "Unused Set (zzz)" in html
    assert "data-set-filter" in html
    assert 'id="setFilterInput"' in html

    owned = client.get("/search", query_string={"owned": "1"}).get_data(as_text=True)
    assert "Test Set (tst)" in owned
    assert "Other Set (xyz)" in owned
    assert "Unused Set (zzz)" not in owned


def test_multiple_sets_are_ored_in_the_query(client, sample_data):
    resp = client.get("/search", query_string=[("set", "tst"), ("set", "xyz")])
    html = resp.get_data(as_text=True)
    assert "Ember Bolt" in html
    assert "Tide Caller" in html
    assert "Steel Guardian" in html
    assert "3 results · via SQLite" in html
    assert 'value="tst" checked' in html
    assert 'value="xyz" checked' in html

    comma = client.get("/search", query_string={"set": "tst,xyz"}).get_data(as_text=True)
    assert "3 results · via SQLite" in comma


def test_set_picker_filter_script_is_loaded(client, sample_data):
    html = client.get("/search").get_data(as_text=True)
    assert '<script src="/static/js/search-filters.js"></script>' in html


# --- Structured fields on SQLite --------------------------------------------


def test_structured_name_type_and_abilities_fields_filter_on_sqlite(client, sample_data):
    by_name = client.get("/search", query_string={"name": "Ember"}).get_data(as_text=True)
    assert "Ember Bolt" in by_name
    assert "Tide Caller" not in by_name
    assert "1 result · via SQLite" in by_name

    creatures = client.get("/search", query_string={"type": "Creature"}).get_data(as_text=True)
    assert "Tide Caller" in creatures
    assert "Steel Guardian" in creatures
    assert "Ember Bolt" not in creatures

    artifacts = client.get("/search", query_string={"type": "Artifact"}).get_data(as_text=True)
    assert "Steel Guardian" in artifacts
    assert "Tide Caller" not in artifacts
    assert "Ember Bolt" not in artifacts

    islandwalk = client.get("/search", query_string={"abilities": "Islandwalk"}).get_data(
        as_text=True
    )
    assert "Tide Caller" in islandwalk
    assert "Ember Bolt" not in islandwalk
    assert "Steel Guardian" not in islandwalk
    assert "1 result · via SQLite" in islandwalk

    vigilance = client.get("/search", query_string={"abilities": "Vigilance"}).get_data(
        as_text=True
    )
    assert "Steel Guardian" in vigilance
    assert "Tide Caller" not in vigilance
    assert "Ember Bolt" not in vigilance

    composed = client.get("/search", query_string={"name": "Ember", "type": "Creature"}).get_data(
        as_text=True
    )
    assert "Ember Bolt" not in composed
    assert "No cards match" in composed


def test_abilities_filter_uses_keyword_abilities_not_incidental_oracle_text(
    client, seed, sample_data
):
    _seed_storm_captain(seed)
    seed.card(
        "Flightless Grunt",
        set_code="tst",
        collector_number="11",
        type_line="Creature — Goblin",
        keywords=["Trample"],
        oracle_text="Target creature gains flying until end of turn.",
    )
    html = client.get("/search", query_string={"abilities": "Flying"}).get_data(as_text=True)
    assert "Storm Captain" in html
    assert "Flightless Grunt" not in html
    assert "1 result · via SQLite" in html

    trample = client.get("/search", query_string={"abilities": "Trample"}).get_data(as_text=True)
    assert "Flightless Grunt" in trample
    assert "Storm Captain" not in trample
    assert "1 result · via SQLite" in trample


def test_structured_card_text_is_symbol_aware_on_sqlite(client, seed, sample_data):
    seed.card(
        "Cinder Rock",
        set_code="tst",
        collector_number="9",
        type_line="Artifact",
        oracle_text="{T}: Add {R}.\nActivate only as a sorcery.",
    )

    for query in ("{R}", "{r}", "Add {R}", "add {r}. activate"):
        html = client.get("/search", query_string={"text": query}).get_data(as_text=True)
        assert "Cinder Rock" in html, query
        assert "Ember Bolt" not in html, query
        assert "Tide Caller" not in html, query

    wrong_symbol = client.get("/search", query_string={"text": "{W}"}).get_data(as_text=True)
    assert "Cinder Rock" not in wrong_symbol
    assert "No cards match" in wrong_symbol

    hybrid = seed.card(
        "Hybrid Charm",
        set_code="tst",
        collector_number="10",
        type_line="Instant",
        oracle_text="{W/U} deals 1 damage.",
    )
    assert hybrid
    for query in ("{U/W}", "{W/U}", "{u/w}"):
        html = client.get("/search", query_string={"text": query}).get_data(as_text=True)
        assert "Hybrid Charm" in html, query


def test_ingested_card_keywords_feed_abilities_search(client, seed, monkeypatch):
    seed.set("tst", "Test Set")
    payload = {
        "id": "tst-sky-dancer",
        "name": "Sky Dancer",
        "set": "tst",
        "set_id": "TST",
        "set_name": "Test Set",
        "collector_number": "1",
        "rarity": "common",
        "mana_cost": "{1}{W}",
        "cmc": 2,
        "type_line": "Creature — Bird",
        "oracle_text": "Flying",
        "colors": ["W"],
        "color_identity": ["W"],
        "keywords": ["Flying"],
        "prices": {"usd": "0.10"},
        "legalities": {},
        "games": ["paper"],
        "finishes": ["nonfoil"],
    }
    monkeypatch.setattr(app_module, "get_cards_by_set", lambda set_code: [payload])
    assert client.post("/fetch_cards/tst").get_json()["success"] is True

    html = client.get("/search", query_string={"abilities": "Flying"}).get_data(as_text=True)
    assert "Sky Dancer" in html
    assert "1 result · via SQLite" in html


# --- Search form layout refinements ------------------------------------------


def test_structured_fields_replace_the_general_search_box(client, sample_data):
    html = client.get("/search").get_data(as_text=True)
    assert "mc-search-bar" not in html
    assert 'name="q"' not in html
    for field in ("card_name", "text", "type", "abilities"):
        assert f'name="{field}"' in html
    # Search button sits in the bottom-right action row after all filters.
    assert html.index("mc-search-actions") > html.index("mc-search-filters")
    actions = html[html.index("mc-search-actions") :]
    assert 'type="submit"' in actions
    assert "Search</button>" in actions


def test_selected_sets_show_as_short_tags_with_overflow_marker(client, seed, sample_data):
    single = client.get("/search", query_string={"set": "tst"}).get_data(as_text=True)
    assert "mc-set-tags" in single
    assert (
        '<span class="mc-set-tag" data-set-code="tst" title="Test Set">'
        '<button type="button" class="mc-set-tag-x" data-remove-set="tst" '
        'aria-label="Remove Test Set">×</button>Test Set</span>'
    ) in single

    # Long set names are shortened to ~12 characters with "..".
    seed.set("lng", "A Very Long Set Name Here")
    long_name = client.get("/search", query_string={"set": "lng"}).get_data(as_text=True)
    assert ">A Very Long ..</span>" in long_name
    assert 'title="A Very Long Set Name Here"' in long_name

    # Four tags are shown; more selected sets add a trailing ".." tag.
    for code, name in (("s3", "Set Three"), ("s4", "Set Four"), ("s5", "Set Five")):
        seed.set(code, name)
    four = client.get(
        "/search",
        query_string=[
            ("set", "tst"),
            ("set", "xyz"),
            ("set", "s3"),
            ("set", "s4"),
        ],
    ).get_data(as_text=True)
    assert four.count('class="mc-set-tag"') == 4
    assert '<span class="mc-set-tag mc-set-tag-more"' not in four

    five = client.get(
        "/search",
        query_string=[
            ("set", "tst"),
            ("set", "xyz"),
            ("set", "s3"),
            ("set", "s4"),
            ("set", "s5"),
        ],
    ).get_data(as_text=True)
    assert five.count('class="mc-set-tag"') == 4
    assert '<span class="mc-set-tag mc-set-tag-more" title="More sets selected">..</span>' in five
