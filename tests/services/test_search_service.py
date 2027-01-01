"""Search service: filters, paging and the card picker, on the portable SQLAlchemy path."""

from conftest import TEST_USER_ID
from sqlalchemy import text

from magic_collector.repositories import search as search_repo
from magic_collector.schemas.requests import CardPickerQuery, SearchQuery
from magic_collector.services import search

OWNER = TEST_USER_ID


class Args(dict):
    """A request.args stand-in: single values, with getlist for repeats."""

    def getlist(self, key):
        value = self.get(key)
        return value if isinstance(value, list) else ([value] if value else [])


def _query(**args):
    return SearchQuery.from_args(Args(args))


def _names(session, **args):
    return [
        r["name"] for r in search.run_search(session, _query(**args), "USD", owner=OWNER).results
    ]


def test_query_parsing_is_lenient_about_bad_values():
    q = _query(
        cmc="abc", price_min="x", rarity="rare,bogus,Common", colors="colorless,w,zz", page="-3"
    )
    assert (q.cmc, q.price_min) == (None, None)
    assert q.rarities == ["rare", "common"]
    assert q.colors == ["C", "W"]
    assert q.page == 1


def test_name_and_type_filters_are_case_insensitive_and_wildcards_are_text(session, sample_data):
    assert _names(session, name="EMBER") == ["Ember Bolt"]
    assert _names(session, type="artifact creature") == ["Steel Guardian"]
    assert _names(session, name="%") == []


def test_price_bounds_compare_numbers_not_text(session, sample_data):
    assert _names(session, price_min="1.00", price_max="2.00") == ["Tide Caller"]
    assert _names(session, price_min="10") == []
    assert _names(session, price_max="0.30") == ["Ember Bolt"]


def test_price_filter_follows_the_display_currency(session, sample_data):
    q = _query(price_min="2.50")
    usd = [r["name"] for r in search.run_search(session, q, "USD", owner=OWNER).results]
    eur = [r["name"] for r in search.run_search(session, q, "EUR", owner=OWNER).results]
    assert usd == ["Steel Guardian"]
    assert eur == ["Steel Guardian"]  # 2.60 EUR
    assert [
        r["name"]
        for r in search.run_search(session, _query(price_min="2.65"), "EUR", owner=OWNER).results
    ] == []


def test_card_text_is_symbol_aware(session, seed):
    seed.set("tst")
    seed.card("Hybrid One", oracle_text="Pay {W/U}: draw a card.")
    seed.card("Hybrid Two", oracle_text="Pay {R}: nothing.")
    assert _names(session, text="{u/w}") == ["Hybrid One"]
    assert _names(session, text="pay   {r}") == ["Hybrid Two"]


def test_abilities_use_keywords_and_fall_back_to_text_only_without_keywords(session, seed):
    seed.set("tst")
    seed.card("Flier", keywords=["Flying"], oracle_text="Gets +1/+1.")
    seed.card("Text Only", oracle_text="Flying, but only as printed text.")
    seed.card("Incidental", keywords=["Haste"], oracle_text="Gains flying until end of turn.")
    assert sorted(_names(session, abilities="flying")) == ["Flier", "Text Only"]


def test_owned_filter_and_quantities(session, sample_data):
    result = search.run_search(session, _query(owned="1"), "USD", owner=OWNER)
    assert [r["name"] for r in result.results] == ["Ember Bolt", "Steel Guardian", "Tide Caller"]
    ember = result.results[0]
    assert (ember["qty_regular"], ember["qty_foil"]) == (3, 1)


def test_paging_clamps_to_the_last_page_and_keeps_filters_in_links(session, seed):
    seed.set("tst")
    for i in range(65):
        seed.card(f"Card {i:02d}", collector_number=str(i))
    first = search.run_search(session, _query(), "USD", owner=OWNER)
    assert (first.total_results, first.total_pages, len(first.results)) == (65, 2, 60)
    past_end = search.run_search(session, _query(page="9", rarity="common"), "USD", owner=OWNER)
    assert (past_end.page, len(past_end.results)) == (2, 5)
    assert "rarity=common" in past_end.filters_qs(page="1")


def test_python_filtered_results_page_too(session, seed):
    seed.set("tst")
    for i in range(65):
        seed.card(f"Card {i:02d}", collector_number=str(i), oracle_text="Draw a card.")
    page_two = search.run_search(session, _query(text="draw", page="2"), "USD", owner=OWNER)
    assert (page_two.total_results, len(page_two.results)) == (65, 5)


def test_colour_modes(session, seed):
    seed.set("tst")
    seed.card("Red", color_identity=["R"])
    seed.card("Gold", color_identity=["R", "G"])
    seed.card("Clear", color_identity=[])
    assert _names(session, colors="R") == ["Red"]  # exact: identity is just R
    assert _names(session, colors="R,G") == ["Gold"]
    assert sorted(_names(session, colors="R", color_mode="commander")) == ["Clear", "Red"]
    assert _names(session, colors="C") == ["Clear"]


def test_card_picker_orders_owned_first_and_caps_results(session, sample_data):
    picker = search.card_picker(session, CardPickerQuery(q="e"), "USD", owner=OWNER)
    assert picker.results == []  # one character is too short
    names = [
        r.name
        for r in search.card_picker(session, CardPickerQuery(q="er"), "USD", owner=OWNER).results
    ]
    assert names == ["Ember Bolt", "Tide Caller"]
    only = search.card_picker(
        session, CardPickerQuery(q="er", scope="owned_only"), "USD", owner=OWNER
    )
    assert all(r.own > 0 for r in only.results)


def test_deck_search_lists_keywords(session, seed):
    seed.set("tst")
    seed.card("Flier", keywords=["Flying"])
    result = search.deck_search(session, _query(name="flier"), "USD", owner=OWNER)
    assert result.results[0].abilities == ["Flying"]
    assert result.engine == "SQLite"


def _set_picker_plan(session, owner):
    """The SQLite query plan of the set picker's statement, one detail line per step."""
    statement = search_repo.set_picker_statement(owner=owner)
    compiled = statement.compile(
        dialect=session.get_bind().dialect, compile_kwargs={"literal_binds": True}
    )
    rows = session.execute(text(f"EXPLAIN QUERY PLAN {compiled}")).all()
    return [str(row[-1]) for row in rows]


def test_set_picker_runs_no_correlated_subquery_per_set(session):
    # ADR 0010: a subquery per set scanned the whole pool once per set (2 s on 1,057 sets).
    for owner in (OWNER, None):
        plan = _set_picker_plan(session, owner)
        assert plan
        assert not any("CORRELATED" in step for step in plan), plan


def test_set_picker_marks_only_the_owners_sets_as_owned(session, seed):
    other = seed.user("other")
    seed.set("aaa", "Alpha Set")
    seed.set("bbb", "Beta Set")
    seed.set("ccc", "Gamma Set")
    seed.card("Mine", set_code="aaa", id="mine")
    seed.card("Theirs", set_code="bbb", id="theirs")
    seed.quantity("mine", 1)
    seed.quantity("theirs", 2, owner=other)

    assert search_repo.set_picker_rows(session, owner=OWNER) == [
        ("aaa", "Alpha Set", True),
        ("bbb", "Beta Set", False),
        ("ccc", "Gamma Set", False),
    ]
    assert [owned for _c, _n, owned in search_repo.set_picker_rows(session, owner=other)] == [
        False,
        True,
        False,
    ]
    assert not any(owned for _c, _n, owned in search_repo.set_picker_rows(session, owner=None))
