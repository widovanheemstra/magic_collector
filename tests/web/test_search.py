import re

from magic_collector import legacy as app_module
from magic_collector.domain.search_text import normalize_search_text


def _seed_storm_captain(seed):
    return seed.card(
        'Storm Captain', set_code='tst', collector_number='9',
        type_line='Creature — Human Wizard', oracle_text='Flying', keywords=['Flying'],
        colors=['U', 'R'], color_identity=['U', 'R'],
    )


def test_search_finds_cards_by_name_or_text_via_sqlite(client, sample_data):
    resp = client.get('/search', query_string={'q': 'Ember'})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    # Elasticsearch is unreachable in tests: results must come from SQLite.
    assert '1 result · via SQLite' in html


def test_search_pagination_keeps_every_filter_parameter(client, seed, sample_data):
    # Pagination only renders past 60 results: seed 61 owned red common cards
    # matching every active filter.
    for i in range(61):
        card_id = seed.card(
            f'Ember Filler {i:02d}', set_code='tst', collector_number=str(i + 10),
            rarity='common', cmc=1, colors=['R'], color_identity=['R'],
            prices={'usd': '0.25', 'eur': '0.20'},
        )
        seed.quantity(card_id, 1)

    resp = client.get('/search', query_string={
        'q': 'Ember', 'set': 'tst', 'rarity': 'common', 'colors': 'R', 'cmc': '1',
        'price_min': '0.01', 'price_max': '99', 'owned': '1',
    })

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # Query-only href carrying every active filter, in filters_qs order (Jinja
    # escapes & in expression output; browsers decode it back). spa-href.js
    # resolves it against /search so the user stays on the search page.
    assert ('href="?q=Ember&amp;set=tst&amp;rarity=common&amp;colors=R&amp;cmc=1'
            '&amp;price_min=0.01&amp;price_max=99&amp;owned=1&amp;page=2"') in html


def test_search_pagination_preserves_structured_fields_and_commander_mode(client, seed, sample_data):
    for i in range(61):
        seed.card(
            f'Ember Filler {i:02d}', set_code='tst', collector_number=str(i + 10),
            rarity='common', cmc=1, type_line='Creature — Elemental',
            oracle_text='Vigilance. {T}: Add {R}.',
            colors=['R'], color_identity=['R'],
            prices={'usd': '0.25', 'eur': '0.20'},
        )

    resp = client.get('/search', query_string={
        'name': 'Ember', 'text': '{R}', 'type': 'Creature', 'abilities': 'Vigilance',
        'colors': 'R', 'color_mode': 'commander', 'page': '2',
    })

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert ('href="?name=Ember&amp;text=%7BR%7D&amp;type=Creature&amp;abilities=Vigilance'
            '&amp;colors=R&amp;color_mode=commander&amp;page=1"') in html


def test_search_set_filter_matches_cards_in_that_set(client, sample_data):
    html = client.get('/search', query_string={'set': 'tst'}).get_data(as_text=True)
    assert 'Ember Bolt' in html
    assert 'Steel Guardian' in html
    assert 'Tide Caller' not in html
    assert '2 results · via SQLite' in html


def test_search_price_range_filters_on_stored_string_prices(client, sample_data):
    # sample_data: Ember Bolt $0.25, Tide Caller $1.50, Steel Guardian $3.00.
    cheap = client.get('/search', query_string={'price_max': '0.30'}).get_data(as_text=True)
    assert 'Ember Bolt' in cheap
    assert 'Tide Caller' not in cheap
    assert 'Steel Guardian' not in cheap
    assert '1 result · via SQLite' in cheap

    mid = client.get('/search', query_string={
        'price_min': '1.00', 'price_max': '2.00',
    }).get_data(as_text=True)
    assert 'Tide Caller' in mid
    assert 'Ember Bolt' not in mid
    assert 'Steel Guardian' not in mid
    assert '1 result · via SQLite' in mid


def test_search_rarity_and_mana_value_filters_still_work(client, sample_data):
    rare = client.get('/search', query_string={'rarity': 'rare'}).get_data(as_text=True)
    assert 'Steel Guardian' in rare
    assert 'Ember Bolt' not in rare
    assert 'Tide Caller' not in rare
    assert '1 result · via SQLite' in rare

    cmc_two = client.get('/search', query_string={'cmc': '2'}).get_data(as_text=True)
    assert 'Tide Caller' in cmc_two
    assert 'Ember Bolt' not in cmc_two
    assert 'Steel Guardian' not in cmc_two
    assert '1 result · via SQLite' in cmc_two


def test_rarity_is_a_visible_multi_select_checkbox_list(client, sample_data):
    html = client.get('/search').get_data(as_text=True)
    assert '<select name="rarity"' not in html
    for rarity in ('common', 'uncommon', 'rare', 'mythic'):
        assert f'name="rarity" value="{rarity}"' in html

    multi = client.get('/search', query_string=[
        ('rarity', 'common'), ('rarity', 'rare'),
    ]).get_data(as_text=True)
    assert 'Ember Bolt' in multi
    assert 'Steel Guardian' in multi
    assert 'Tide Caller' not in multi
    assert '2 results · via SQLite' in multi
    assert 'name="rarity" value="common" checked' in multi
    assert 'name="rarity" value="rare" checked' in multi
    assert 'name="rarity" value="mythic" checked' not in multi

    comma = client.get('/search', query_string={'rarity': 'common,rare'}).get_data(as_text=True)
    assert '2 results · via SQLite' in comma


# --- Colors: pips, colorless, multi-select, exact vs Commander modes --------

def test_color_pips_are_multiselect_with_a_selected_state_and_colorless(client, sample_data):
    html = client.get('/search', query_string=[
        ('colors', 'R'), ('colors', 'U'),
    ]).get_data(as_text=True)
    assert 'name="colors" value="C"' in html
    assert 'name="colors" value="R" checked' in html
    assert 'name="colors" value="U" checked' in html
    # No pip is ever disabled: multi-select works at any time.
    assert 'name="colors" value="W" checked' not in html


def test_exact_color_mode_ands_all_selected_colors(client, seed, sample_data):
    _seed_storm_captain(seed)

    both = client.get('/search', query_string=[
        ('colors', 'R'), ('colors', 'U'), ('color_mode', 'exact'),
    ]).get_data(as_text=True)
    assert 'Storm Captain' in both
    assert 'Ember Bolt' not in both
    assert 'Tide Caller' not in both
    assert 'Steel Guardian' not in both
    assert '1 result · via SQLite' in both

    red = client.get('/search', query_string={'colors': 'R', 'color_mode': 'exact'}).get_data(as_text=True)
    # Exact/AND means "has every selected color": multicolor identities that
    # include R still match a single R selection.
    assert 'Ember Bolt' in red
    assert 'Storm Captain' in red
    assert 'Tide Caller' not in red
    assert 'Steel Guardian' not in red
    assert '2 results · via SQLite' in red


def test_commander_color_mode_accepts_identity_subset_of_selection(client, seed, sample_data):
    _seed_storm_captain(seed)

    red = client.get('/search', query_string={
        'colors': 'R', 'color_mode': 'commander',
    }).get_data(as_text=True)
    # Ember is mono-red; Steel Guardian is colorless (empty identity fits any selection).
    assert 'Ember Bolt' in red
    assert 'Steel Guardian' in red
    assert 'Tide Caller' not in red
    assert 'Storm Captain' not in red
    assert '2 results · via SQLite' in red

    izzet = client.get('/search', query_string={
        'colors': 'U,R', 'color_mode': 'commander',
    }).get_data(as_text=True)
    assert 'Storm Captain' in izzet
    assert 'Ember Bolt' in izzet
    assert 'Tide Caller' in izzet
    assert 'Steel Guardian' in izzet


def test_colorless_pip_matches_only_cards_with_empty_color_identity(client, sample_data):
    exact = client.get('/search', query_string={'colors': 'C'}).get_data(as_text=True)
    assert 'Steel Guardian' in exact
    assert 'Ember Bolt' not in exact
    assert 'Tide Caller' not in exact
    assert '1 result · via SQLite' in exact

    commander = client.get('/search', query_string={
        'colors': 'C', 'color_mode': 'commander',
    }).get_data(as_text=True)
    assert 'Steel Guardian' in commander
    assert 'Ember Bolt' not in commander
    assert 'Tide Caller' not in commander
    assert '1 result · via SQLite' in commander


def test_color_mode_toggle_is_a_switch_under_the_pips(client, sample_data):
    html = client.get('/search', query_string={'color_mode': 'commander'}).get_data(as_text=True)
    assert 'role="switch"' in html
    assert 'name="color_mode" value="commander" checked' in html
    assert '>Exact<' in html
    assert '>Any<' in html
    assert 'Commander colors' not in html
    assert html.index('mc-color-picker') < html.index('mc-switch')
    assert html.index('mc-color-group') < html.index('mc-color-picker') < html.index('mc-switch')

    exact = client.get('/search').get_data(as_text=True)
    assert 'name="color_mode" value="commander"' in exact
    assert 'name="color_mode" value="commander" checked' not in exact


# --- Owned filter, set list and multi-set picker ----------------------------

def test_owned_filter_is_first_and_limits_set_list_to_owned_sets(client, seed, sample_data):
    seed.set('zzz', 'Unused Set')
    seed.card('Unused Card', set_code='zzz', collector_number='1')

    html = client.get('/search').get_data(as_text=True)
    assert html.index('name="owned"') < html.index('mc-set-picker')
    assert html.index('name="owned"') < html.index('name="set"')
    assert 'mc-set-owned-group' in html
    assert 'Unused Set (zzz)' in html
    assert 'data-set-filter' in html
    assert 'id="setFilterInput"' in html

    owned = client.get('/search', query_string={'owned': '1'}).get_data(as_text=True)
    assert 'Test Set (tst)' in owned
    assert 'Other Set (xyz)' in owned
    assert 'Unused Set (zzz)' not in owned


def test_multiple_sets_are_ored_in_the_query(client, sample_data):
    resp = client.get('/search', query_string=[('set', 'tst'), ('set', 'xyz')])
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    assert 'Tide Caller' in html
    assert 'Steel Guardian' in html
    assert '3 results · via SQLite' in html
    assert 'value="tst" checked' in html
    assert 'value="xyz" checked' in html

    comma = client.get('/search', query_string={'set': 'tst,xyz'}).get_data(as_text=True)
    assert '3 results · via SQLite' in comma


def test_set_picker_filter_script_is_loaded(client, sample_data):
    html = client.get('/search').get_data(as_text=True)
    assert '<script src="/static/js/search-filters.js"></script>' in html


# --- Structured fields on SQLite --------------------------------------------

def test_structured_name_type_and_abilities_fields_filter_on_sqlite(client, sample_data):
    by_name = client.get('/search', query_string={'name': 'Ember'}).get_data(as_text=True)
    assert 'Ember Bolt' in by_name
    assert 'Tide Caller' not in by_name
    assert '1 result · via SQLite' in by_name

    creatures = client.get('/search', query_string={'type': 'Creature'}).get_data(as_text=True)
    assert 'Tide Caller' in creatures
    assert 'Steel Guardian' in creatures
    assert 'Ember Bolt' not in creatures

    artifacts = client.get('/search', query_string={'type': 'Artifact'}).get_data(as_text=True)
    assert 'Steel Guardian' in artifacts
    assert 'Tide Caller' not in artifacts
    assert 'Ember Bolt' not in artifacts

    islandwalk = client.get('/search', query_string={'abilities': 'Islandwalk'}).get_data(as_text=True)
    assert 'Tide Caller' in islandwalk
    assert 'Ember Bolt' not in islandwalk
    assert 'Steel Guardian' not in islandwalk
    assert '1 result · via SQLite' in islandwalk

    vigilance = client.get('/search', query_string={'abilities': 'Vigilance'}).get_data(as_text=True)
    assert 'Steel Guardian' in vigilance
    assert 'Tide Caller' not in vigilance
    assert 'Ember Bolt' not in vigilance

    composed = client.get('/search', query_string={'name': 'Ember', 'type': 'Creature'}).get_data(as_text=True)
    assert 'Ember Bolt' not in composed
    assert 'No cards match' in composed


def test_abilities_filter_uses_keyword_abilities_not_incidental_oracle_text(client, seed, sample_data):
    _seed_storm_captain(seed)
    seed.card(
        'Flightless Grunt', set_code='tst', collector_number='11',
        type_line='Creature — Goblin', keywords=['Trample'],
        oracle_text='Target creature gains flying until end of turn.',
    )
    html = client.get('/search', query_string={'abilities': 'Flying'}).get_data(as_text=True)
    assert 'Storm Captain' in html
    assert 'Flightless Grunt' not in html
    assert '1 result · via SQLite' in html

    trample = client.get('/search', query_string={'abilities': 'Trample'}).get_data(as_text=True)
    assert 'Flightless Grunt' in trample
    assert 'Storm Captain' not in trample
    assert '1 result · via SQLite' in trample


def test_structured_card_text_is_symbol_aware_on_sqlite(client, seed, sample_data):
    seed.card(
        'Cinder Rock', set_code='tst', collector_number='9', type_line='Artifact',
        oracle_text='{T}: Add {R}.\nActivate only as a sorcery.',
    )

    for query in ('{R}', '{r}', 'Add {R}', 'add {r}. activate'):
        html = client.get('/search', query_string={'text': query}).get_data(as_text=True)
        assert 'Cinder Rock' in html, query
        assert 'Ember Bolt' not in html, query
        assert 'Tide Caller' not in html, query

    wrong_symbol = client.get('/search', query_string={'text': '{W}'}).get_data(as_text=True)
    assert 'Cinder Rock' not in wrong_symbol
    assert 'No cards match' in wrong_symbol

    hybrid = seed.card(
        'Hybrid Charm', set_code='tst', collector_number='10', type_line='Instant',
        oracle_text='{W/U} deals 1 damage.',
    )
    assert hybrid
    for query in ('{U/W}', '{W/U}', '{u/w}'):
        html = client.get('/search', query_string={'text': query}).get_data(as_text=True)
        assert 'Hybrid Charm' in html, query


def test_ingested_card_keywords_feed_abilities_search(client, seed, monkeypatch):
    seed.set('tst', 'Test Set')
    payload = {
        'id': 'tst-sky-dancer', 'name': 'Sky Dancer', 'set': 'tst', 'set_id': 'TST',
        'set_name': 'Test Set', 'collector_number': '1', 'rarity': 'common',
        'mana_cost': '{1}{W}', 'cmc': 2, 'type_line': 'Creature — Bird',
        'oracle_text': 'Flying', 'colors': ['W'], 'color_identity': ['W'],
        'keywords': ['Flying'], 'prices': {'usd': '0.10'},
        'legalities': {}, 'games': ['paper'], 'finishes': ['nonfoil'],
    }
    monkeypatch.setattr(app_module, 'get_cards_by_set', lambda set_code: [payload])
    assert client.post('/fetch_cards/tst').get_json()['success'] is True

    html = client.get('/search', query_string={'abilities': 'Flying'}).get_data(as_text=True)
    assert 'Sky Dancer' in html
    assert '1 result · via SQLite' in html


# --- Elasticsearch backend parity -------------------------------------------

class FakeElasticsearch:
    """Minimal ES stand-in evaluating the clauses or query shapes the route sends.

    Clause behavior follows Elasticsearch semantics for the features the search
    route uses: keyword term/terms, wildcard on keyword fields, exists, bool,
    and numeric ranges. This lets the route be exercised end to end when the
    backend is available.
    """

    def __init__(self, docs):
        self.docs = docs

    def search(self, index, body):
        query = body.get('query', {})
        if 'match_all' in query:
            matched = list(self.docs)
        else:
            matched = [doc for doc in self.docs if _es_clause_matches(doc, query)]
        start = body.get('from', 0)
        size = body.get('size', len(matched))
        page = matched[start:start + size]
        return {
            'hits': {
                'total': {'value': len(matched)},
                'hits': [{'_source': doc} for doc in page],
            }
        }


def _es_values(doc, field):
    if field in doc:
        value = doc[field]
    elif field.endswith('.keyword') and field[:-len('.keyword')] in doc:
        value = doc[field[:-len('.keyword')]]
    else:
        value = doc
        for part in field.split('.'):
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                return []
    if isinstance(value, list):
        return value
    return [] if value is None else [value]


def _wildcard_regex(pattern):
    out = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == '\\' and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        if char == '*':
            out.append('.*')
        elif char == '?':
            out.append('.')
        else:
            out.append(re.escape(char))
        i += 1
    return ''.join(out)


def _es_clause_matches(doc, clause):
    if 'bool' in clause:
        bool_query = clause['bool']
        must = bool_query.get('must', [])
        must_not = bool_query.get('must_not', [])
        should = bool_query.get('should', [])
        if not all(_es_clause_matches(doc, c) for c in must):
            return False
        if any(_es_clause_matches(doc, c) for c in must_not):
            return False
        if should:
            minimum = bool_query.get('minimum_should_match', 0 if must else 1)
            return sum(1 for c in should if _es_clause_matches(doc, c)) >= minimum
        return True
    if 'term' in clause:
        field, spec = next(iter(clause['term'].items()))
        wanted = spec.get('value', spec) if isinstance(spec, dict) else spec
        return any(str(value) == str(wanted) for value in _es_values(doc, field))
    if 'terms' in clause:
        field, wanted = next(iter(clause['terms'].items()))
        allowed = {str(value) for value in wanted}
        return any(str(value) in allowed for value in _es_values(doc, field))
    if 'wildcard' in clause:
        field, spec = next(iter(clause['wildcard'].items()))
        pattern = spec.get('value', spec) if isinstance(spec, dict) else spec
        flags = re.IGNORECASE if isinstance(spec, dict) and spec.get('case_insensitive') else 0
        regex = _wildcard_regex(str(pattern))
        return any(re.fullmatch(regex, str(value), flags) for value in _es_values(doc, field))
    if 'exists' in clause:
        return bool(_es_values(doc, clause['exists']['field']))
    if 'range' in clause:
        field, bounds = next(iter(clause['range'].items()))
        value = doc.get(field)
        if value is None:
            return False
        return all(
            (bound == 'gte' and value >= limit) or (bound == 'lte' and value <= limit)
            for bound, limit in bounds.items()
        )
    raise AssertionError(f'FakeElasticsearch cannot evaluate clause: {clause}')


def _es_card(card_id, name, set_code, set_name, type_line, oracle_text, rarity='common',
             collector_number='1', mana_cost='', cmc=0, color_identity=(),
             keywords=(), prices=None):
    return {
        'id': card_id, 'name': name, 'set_code': set_code, 'set_name': set_name,
        'type_line': type_line, 'oracle_text': oracle_text,
        'oracle_text_search': normalize_search_text(oracle_text),
        'keywords': list(keywords),
        'rarity': rarity,
        'collector_number': collector_number, 'mana_cost': mana_cost, 'cmc': cmc,
        'color_identity': list(color_identity), 'power': None, 'toughness': None,
        'prices': prices or {'usd': 0.25, 'eur': 0.20, 'usd_foil': 1.0, 'eur_foil': 0.9},
        'image_uris': {}, 'card_faces': [],
    }


def _es_fixture():
    return [
        _es_card('tst-ember', 'Ember Bolt', 'tst', 'Test Set', 'Instant',
                 'Ember Bolt deals 3 damage to any target.', color_identity=['R'],
                 mana_cost='{R}', cmc=1),
        _es_card('xyz-tide', 'Tide Caller', 'xyz', 'Other Set', 'Creature — Merfolk Wizard',
                 'Islandwalk', rarity='uncommon', collector_number='17',
                 color_identity=['U'], mana_cost='{1}{U}', cmc=2,
                 keywords=['Islandwalk']),
        _es_card('tst-steel', 'Steel Guardian', 'tst', 'Test Set',
                 'Artifact Creature — Golem', 'Vigilance', rarity='rare',
                 collector_number='42', mana_cost='{3}', cmc=3,
                 keywords=['Vigilance']),
        _es_card('tst-storm', 'Storm Captain', 'tst', 'Test Set',
                 'Creature — Human Wizard', 'Flying', collector_number='9',
                 color_identity=['U', 'R'], keywords=['Flying']),
        _es_card('tst-cinder', 'Cinder Rock', 'tst', 'Test Set', 'Artifact',
                 '{T}: Add {R}.', collector_number='10'),
        _es_card('tst-hybrid', 'Hybrid Charm', 'tst', 'Test Set', 'Instant',
                 '{W/U} deals 1 damage.', collector_number='12',
                 color_identity=['W', 'U']),
        _es_card('tst-flightless', 'Flightless Grunt', 'tst', 'Test Set',
                 'Creature — Goblin',
                 'Target creature gains flying until end of turn.',
                 collector_number='11', color_identity=['R'], keywords=['Trample']),
    ]


def test_structured_fields_compose_on_elasticsearch_when_available(client, monkeypatch):
    fake = FakeElasticsearch(_es_fixture())
    monkeypatch.setattr(app_module, 'es_search_backend', lambda: (fake, 'mtg_cards'))

    cases = [
        ({'name': 'Tid'}, 'Tide Caller'),            # partial name matches like SQLite
        ({'text': 'Islandwalk'}, 'Tide Caller'),
        ({'text': '{R}'}, 'Cinder Rock'),
        ({'text': '{U/W}'}, 'Hybrid Charm'),         # hybrid symbol order is normalized
        ({'type': 'Merf'}, 'Tide Caller'),           # partial type matches like SQLite
        ({'abilities': 'Vigilance'}, 'Steel Guardian'),
    ]
    for params, expected in cases:
        html = client.get('/search', query_string=params).get_data(as_text=True)
        assert expected in html, params
        assert 'via Elasticsearch' in html, params
        assert 'Ember Bolt' not in html, params

    symbol_mismatch = client.get('/search', query_string={'text': '{W}'}).get_data(as_text=True)
    assert 'Hybrid Charm' not in symbol_mismatch

    combined = client.get('/search', query_string={
        'name': 'Tide', 'text': 'Islandwalk', 'type': 'Merfolk', 'abilities': 'Islandwalk',
    }).get_data(as_text=True)
    assert 'Tide Caller' in combined
    assert '1 result · via Elasticsearch' in combined


def test_elasticsearch_abilities_use_keyword_abilities_not_incidental_oracle_text(client, monkeypatch):
    fake = FakeElasticsearch(_es_fixture())
    monkeypatch.setattr(app_module, 'es_search_backend', lambda: (fake, 'mtg_cards'))

    html = client.get('/search', query_string={'abilities': 'Flying'}).get_data(as_text=True)
    assert 'Storm Captain' in html
    assert 'Flightless Grunt' not in html
    assert '1 result · via Elasticsearch' in html


def test_elasticsearch_supports_multiple_sets_and_color_modes(client, monkeypatch):
    fake = FakeElasticsearch(_es_fixture())
    monkeypatch.setattr(app_module, 'es_search_backend', lambda: (fake, 'mtg_cards'))

    multi = client.get('/search', query_string=[('set', 'tst'), ('set', 'xyz')]).get_data(as_text=True)
    assert 'Ember Bolt' in multi
    assert 'Tide Caller' in multi
    assert 'Steel Guardian' in multi

    exact = client.get('/search', query_string=[
        ('colors', 'R'), ('colors', 'U'), ('color_mode', 'exact'),
    ]).get_data(as_text=True)
    assert 'Storm Captain' in exact
    assert 'Ember Bolt' not in exact
    assert 'Steel Guardian' not in exact

    commander = client.get('/search', query_string={
        'colors': 'R', 'color_mode': 'commander',
    }).get_data(as_text=True)
    assert 'Ember Bolt' in commander
    assert 'Steel Guardian' in commander
    assert 'Tide Caller' not in commander
    assert 'Storm Captain' not in commander

    colorless = client.get('/search', query_string={'colors': 'C'}).get_data(as_text=True)
    assert 'Steel Guardian' in colorless
    assert 'Ember Bolt' not in colorless
    assert 'Tide Caller' not in colorless
    assert 'Storm Captain' not in colorless


def test_owned_only_forces_sqlite_even_when_elasticsearch_is_available(client, monkeypatch, sample_data):
    fake = FakeElasticsearch(_es_fixture())
    monkeypatch.setattr(app_module, 'es_search_backend', lambda: (fake, 'mtg_cards'))

    html = client.get('/search', query_string={'owned': '1', 'name': 'Tide'}).get_data(as_text=True)
    assert 'Tide Caller' in html
    assert 'via SQLite' in html


# --- Search form layout refinements ------------------------------------------

def test_structured_fields_replace_the_general_search_box(client, sample_data):
    html = client.get('/search').get_data(as_text=True)
    assert 'mc-search-bar' not in html
    assert 'name="q"' not in html
    for field in ('card_name', 'text', 'type', 'abilities'):
        assert f'name="{field}"' in html
    # Search button sits in the bottom-right action row after all filters.
    assert html.index('mc-search-actions') > html.index('mc-search-filters')
    actions = html[html.index('mc-search-actions'):]
    assert 'type="submit"' in actions
    assert 'Search</button>' in actions


def test_selected_sets_show_as_short_tags_with_overflow_marker(client, seed, sample_data):
    single = client.get('/search', query_string={'set': 'tst'}).get_data(as_text=True)
    assert 'mc-set-tags' in single
    assert ('<span class="mc-set-tag" data-set-code="tst" title="Test Set">'
            '<button type="button" class="mc-set-tag-x" data-remove-set="tst" '
            'aria-label="Remove Test Set">×</button>Test Set</span>') in single

    # Long set names are shortened to ~12 characters with "..".
    seed.set('lng', 'A Very Long Set Name Here')
    long_name = client.get('/search', query_string={'set': 'lng'}).get_data(as_text=True)
    assert '>A Very Long ..</span>' in long_name
    assert 'title="A Very Long Set Name Here"' in long_name

    # Four tags are shown; more selected sets add a trailing ".." tag.
    for code, name in (('s3', 'Set Three'), ('s4', 'Set Four'), ('s5', 'Set Five')):
        seed.set(code, name)
    four = client.get('/search', query_string=[
        ('set', 'tst'), ('set', 'xyz'), ('set', 's3'), ('set', 's4'),
    ]).get_data(as_text=True)
    assert four.count('class="mc-set-tag"') == 4
    assert '<span class="mc-set-tag mc-set-tag-more"' not in four

    five = client.get('/search', query_string=[
        ('set', 'tst'), ('set', 'xyz'), ('set', 's3'), ('set', 's4'), ('set', 's5'),
    ]).get_data(as_text=True)
    assert five.count('class="mc-set-tag"') == 4
    assert '<span class="mc-set-tag mc-set-tag-more" title="More sets selected">..</span>' in five
