import app as app_module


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
    seed.card(
        'Storm Captain', set_code='tst', collector_number='9',
        type_line='Creature — Human Wizard', oracle_text='Flying',
        colors=['U', 'R'], color_identity=['U', 'R'],
    )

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
    seed.card(
        'Storm Captain', set_code='tst', collector_number='9',
        type_line='Creature — Human Wizard', oracle_text='Flying',
        colors=['U', 'R'], color_identity=['U', 'R'],
    )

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


def test_color_mode_toggle_is_rendered_with_selected_state(client, sample_data):
    html = client.get('/search', query_string={'color_mode': 'commander'}).get_data(as_text=True)
    assert 'name="color_mode" value="exact"' in html
    assert 'name="color_mode" value="commander" checked' in html
    assert 'Commander colors' in html


# --- Owned filter, set list and multi-set picker ----------------------------

def test_owned_filter_is_first_and_limits_set_list_to_owned_sets(client, seed, sample_data):
    seed.set('zzz', 'Unused Set')
    seed.card('Unused Card', set_code='zzz', collector_number='1')

    html = client.get('/search').get_data(as_text=True)
    assert html.index('name="owned"') < html.index('mc-set-picker')
    assert html.index('name="owned"') < html.index('name="set"')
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


# --- Elasticsearch backend parity -------------------------------------------

class FakeElasticsearch:
    """Minimal ES stand-in evaluating the query clauses the search route sends.

    Clause behavior follows Elasticsearch semantics (keyword terms, analyzed
    match/match_phrase tokens, exists, ranges) so the route is exercised end to
    end when the backend is available.
    """

    def __init__(self, docs):
        self.docs = docs
        self.bodies = []

    def search(self, index, body):
        self.bodies.append(body)
        query = body.get('query', {})
        if 'match_all' in query:
            matched = list(self.docs)
        else:
            bool_query = query.get('bool', {})
            must = bool_query.get('must', [])
            must_not = bool_query.get('must_not', [])
            matched = [
                doc for doc in self.docs
                if all(_es_clause_matches(doc, clause) for clause in must)
                and not any(_es_clause_matches(doc, clause) for clause in must_not)
            ]
        start = body.get('from', 0)
        size = body.get('size', len(matched))
        page = matched[start:start + size]
        return {
            'hits': {
                'total': {'value': len(matched)},
                'hits': [{'_source': doc} for doc in page],
            }
        }


def _es_tokens(value):
    import re
    return re.findall(r'[a-z0-9]+', str(value or '').lower())


def _es_values(doc, field):
    value = doc.get(field)
    if isinstance(value, list):
        return value
    return [] if value is None else [value]


def _es_clause_matches(doc, clause):
    if 'term' in clause:
        field, spec = next(iter(clause['term'].items()))
        wanted = spec.get('value', spec) if isinstance(spec, dict) else spec
        return any(str(value) == str(wanted) for value in _es_values(doc, field))
    if 'terms' in clause:
        field, wanted = next(iter(clause['terms'].items()))
        allowed = {str(value) for value in wanted}
        return any(str(value) in allowed for value in _es_values(doc, field))
    if 'match' in clause:
        field, spec = next(iter(clause['match'].items()))
        wanted = spec.get('query') if isinstance(spec, dict) else spec
        tokens = _es_tokens(' '.join(str(value) for value in _es_values(doc, field)))
        return all(token in tokens for token in _es_tokens(wanted))
    if 'match_phrase' in clause:
        field, spec = next(iter(clause['match_phrase'].items()))
        wanted = spec.get('query') if isinstance(spec, dict) else spec
        tokens = _es_tokens(' '.join(str(value) for value in _es_values(doc, field)))
        wanted_tokens = _es_tokens(wanted)
        if not wanted_tokens:
            return True
        return any(
            tokens[i:i + len(wanted_tokens)] == wanted_tokens
            for i in range(len(tokens) - len(wanted_tokens) + 1)
        )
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
             prices=None):
    return {
        'id': card_id, 'name': name, 'set_code': set_code, 'set_name': set_name,
        'type_line': type_line, 'oracle_text': oracle_text, 'rarity': rarity,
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
                 color_identity=['U'], mana_cost='{1}{U}', cmc=2),
        _es_card('tst-steel', 'Steel Guardian', 'tst', 'Test Set',
                 'Artifact Creature — Golem', 'Vigilance', rarity='rare',
                 collector_number='42', mana_cost='{3}', cmc=3),
        _es_card('tst-storm', 'Storm Captain', 'tst', 'Test Set',
                 'Creature — Human Wizard', 'Flying', collector_number='9',
                 color_identity=['U', 'R']),
        _es_card('tst-cinder', 'Cinder Rock', 'tst', 'Test Set', 'Artifact',
                 '{T}: Add {R}.', collector_number='10'),
    ]


def test_structured_fields_compose_on_elasticsearch_when_available(client, monkeypatch):
    fake = FakeElasticsearch(_es_fixture())
    monkeypatch.setattr(app_module, 'es_search_backend', lambda: (fake, 'mtg_cards'))

    cases = [
        ({'name': 'Tide'}, 'Tide Caller'),
        ({'text': 'Islandwalk'}, 'Tide Caller'),
        ({'text': '{R}'}, 'Cinder Rock'),
        ({'type': 'Merfolk'}, 'Tide Caller'),
        ({'abilities': 'Vigilance'}, 'Steel Guardian'),
    ]
    for params, expected in cases:
        html = client.get('/search', query_string=params).get_data(as_text=True)
        assert expected in html, params
        assert 'via Elasticsearch' in html, params
        assert 'Ember Bolt' not in html or expected == 'Ember Bolt', params

    # The combined request sends every field as a must clause.
    fake.bodies.clear()
    html = client.get('/search', query_string={
        'name': 'Tide', 'text': 'Islandwalk', 'type': 'Merfolk', 'abilities': 'Islandwalk',
    }).get_data(as_text=True)
    assert 'Tide Caller' in html
    assert '1 result · via Elasticsearch' in html
    must = fake.bodies[0]['query']['bool']['must']
    assert {'match': {'name': {'query': 'Tide', 'operator': 'and'}}} in must
    assert {'match_phrase': {'oracle_text': 'Islandwalk'}} in must
    assert {'match': {'type_line': {'query': 'Merfolk', 'operator': 'and'}}} in must


def test_elasticsearch_supports_multiple_sets_and_color_modes(client, monkeypatch):
    fake = FakeElasticsearch(_es_fixture())
    monkeypatch.setattr(app_module, 'es_search_backend', lambda: (fake, 'mtg_cards'))

    multi = client.get('/search', query_string=[('set', 'tst'), ('set', 'xyz')]).get_data(as_text=True)
    assert 'Ember Bolt' in multi
    assert 'Tide Caller' in multi
    assert 'Steel Guardian' in multi
    assert {'terms': {'set_code': ['tst', 'xyz']}} in fake.bodies[-1]['query']['bool']['must']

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
    assert fake.bodies == []