"""Ticket 05: binders are views over the single pool.

Seams: the Flask test client against the throwaway SQLite database, plus the
rendered HTML and resulting database rows. Assertions are external behavior.
"""
import re
from contextlib import closing

from conftest import connect


def _pool_rows(card_id):
    with closing(connect()) as conn:
        return {
            bool(is_foil): qty
            for is_foil, qty in conn.execute(
                'SELECT is_foil, quantity FROM user_collection WHERE card_id = ?',
                (card_id,),
            )
        }


def _memberships(group_id):
    with closing(connect()) as conn:
        return {
            r[0] for r in conn.execute(
                'SELECT card_id FROM binder_cards WHERE group_id = ?', (group_id,)
            )
        }


def test_binder_page_shows_pool_foil_split_and_remove_control(client, sample_data):
    favorites = sample_data.binder_ids['favorites']
    ember = sample_data.card_ids['ember']
    # Ember is owned in the pool (3 non-foil, 1 foil) and picked into Favorites.
    with closing(connect()) as conn:
        conn.execute(
            'INSERT OR IGNORE INTO binder_cards (group_id, card_id) VALUES (?, ?)',
            (favorites, ember),
        )
        conn.commit()

    html = client.get(f'/collection/{favorites}').get_data(as_text=True)

    assert 'Ember Bolt' in html
    assert 'data-remove-binder-card="' + ember + '"' in html
    # Both finishes show the pool quantities.
    assert 'id="qty-' + ember + '-0" data-finish="0">3<' in html
    assert 'id="qty-' + ember + '-1" data-finish="1">1<' in html


def test_remove_from_binder_removes_membership_only(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']
    assert _memberships(favorites) == {tide}

    resp = client.post(
        f'/collection_groups/{favorites}/cards/remove',
        json={'card_id': tide},
    )
    assert resp.status_code == 200
    assert resp.get_json()['success'] is True

    assert _memberships(favorites) == set()
    assert _pool_rows(tide) == {False: 2}

    # Gone from the binder page, still on My Collection with its quantity.
    binder_html = client.get(f'/collection/{favorites}').get_data(as_text=True)
    assert 'Tide Caller' not in binder_html
    my_collection = sample_data.my_collection_id
    pool_html = client.get(f'/collection/{my_collection}').get_data(as_text=True)
    assert 'Tide Caller' in pool_html
    assert 'id="qty-' + tide + '-0" data-finish="0">2<' in pool_html


def test_removing_card_from_every_binder_keeps_it_in_pool(client, sample_data):
    first = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']
    with closing(connect()) as conn:
        conn.execute('INSERT INTO collection_groups (name) VALUES (?)', ('Second',))
        second = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.execute(
            'INSERT INTO binder_cards (group_id, card_id) VALUES (?, ?)', (second, tide)
        )
        conn.commit()

    for gid in (first, second):
        resp = client.post(f'/collection_groups/{gid}/cards/remove', json={'card_id': tide})
        assert resp.get_json()['success'] is True

    assert _memberships(first) == set()
    assert _memberships(second) == set()
    assert _pool_rows(tide) == {False: 2}


def test_remove_from_my_collection_or_binder_in_binder_rejected(client, sample_data):
    my_collection = sample_data.my_collection_id
    tide = sample_data.card_ids['tide']

    resp = client.post(
        f'/collection_groups/{my_collection}/cards/remove', json={'card_id': tide}
    )
    assert resp.status_code == 400
    assert resp.get_json()['success'] is False
    assert _pool_rows(tide) == {False: 2}


def test_add_card_to_binder_is_membership_only_no_duplicate_ownership(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']
    ember = sample_data.card_ids['ember']
    assert ember not in _memberships(favorites)

    resp = client.post(
        f'/collection_groups/{favorites}/cards/add',
        json={'card_id': ember},
    )
    assert resp.status_code == 200
    assert resp.get_json()['success'] is True

    assert ember in _memberships(favorites)
    # Ownership rows unchanged: still one row per finish with the same quantities.
    assert _pool_rows(ember) == {False: 3, True: 1}
    rows = db.execute(
        'SELECT COUNT(*) FROM user_collection WHERE card_id = ?', (ember,)
    ).fetchone()[0]
    assert rows == 2
    # The binder displays the pool quantity, not a copied quantity.
    html = client.get(f'/collection/{favorites}').get_data(as_text=True)
    assert 'id="qty-' + ember + '-0" data-finish="0">3<' in html


def test_add_unowned_card_to_binder_rejected(client, sample_data):
    favorites = sample_data.binder_ids['favorites']
    with closing(connect()) as conn:
        conn.execute('DELETE FROM user_collection WHERE card_id = ?', ('tst-steel-guardian',))
        conn.commit()

    resp = client.post(
        f'/collection_groups/{favorites}/cards/add',
        json={'card_id': 'tst-steel-guardian'},
    )
    assert resp.status_code == 400
    assert resp.get_json()['success'] is False
    assert 'tst-steel-guardian' not in _memberships(favorites)


def test_binder_stepper_edits_pool_and_is_reflected_everywhere(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']
    my_collection = sample_data.my_collection_id

    resp = client.post('/update_collection_quantity', json={
        'card_id': tide, 'quantity': 5, 'is_foil': False, 'group_id': favorites,
    })
    assert resp.get_json()['success'] is True
    assert _pool_rows(tide) == {False: 5}

    # Binder page, My Collection page, and the collection header all agree.
    binder_html = client.get(f'/collection/{favorites}').get_data(as_text=True)
    assert 'id="qty-' + tide + '-0" data-finish="0">5<' in binder_html
    pool_html = client.get(f'/collection/{my_collection}').get_data(as_text=True)
    assert 'id="qty-' + tide + '-0" data-finish="0">5<' in pool_html

    # Pool: Ember 3+1, Steel 1, Tide 5 = 10 copies, 3 unique.
    collection_html = client.get('/collection').get_data(as_text=True)
    assert '10 cards · 3 unique' in collection_html


def test_sidebar_binder_badges_and_totals_read_from_pool(client, sample_data):
    favorites = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']
    second = None
    with closing(connect()) as conn:
        conn.execute('INSERT INTO collection_groups (name) VALUES (?)', ('Second',))
        second = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.execute(
            'INSERT INTO binder_cards (group_id, card_id) VALUES (?, ?)', (second, tide)
        )
        conn.commit()

    html = client.get('/collection').get_data(as_text=True)
    # Both binders show Tide's pool count (2 unique in each), while the pool
    # itself keeps 7 total copies and 3 unique cards — no double counting.
    assert '7 cards · 3 unique' in html
    assert 'data-spa-binder="%s"' % favorites in html
    assert 'data-spa-binder="%s"' % second in html
    # Each custom binder badge is its unique pool-card count (1).
    for gid in (favorites, second):
        m = re.search(
            r'data-spa-binder="%s"[^>]*>\s*<span>[^<]+</span>\s*<span class="mc-binder-count">(\d+)</span>' % gid,
            html,
        )
        assert m, f'binder {gid} missing from sidebar'
        assert m.group(1) == '1'


def test_card_detail_has_binder_membership_toggles(client, sample_data):
    tide = sample_data.card_ids['tide']
    favorites = sample_data.binder_ids['favorites']
    ember = sample_data.card_ids['ember']

    html = client.get(f'/card/{tide}').get_data(as_text=True)
    assert 'Binders' in html
    assert f'data-group-id="{favorites}" checked' in html

    # Ember is owned but not picked into Favorites: toggle exists unchecked.
    html = client.get(f'/card/{ember}').get_data(as_text=True)
    assert f'data-group-id="{favorites}"' in html
    assert f'data-group-id="{favorites}" checked' not in html


def test_create_binder_and_hand_pick_cards_makes_no_duplicate_ownership(client, db, sample_data):
    ember = sample_data.card_ids['ember']
    steel = sample_data.card_ids['steel']

    resp = client.post('/collection_groups', data={'name': 'Mono Red'})
    assert resp.status_code == 302
    new_group = db.execute(
        "SELECT id FROM collection_groups WHERE name = 'Mono Red'"
    ).fetchone()['id']

    for card_id in (ember, steel):
        add = client.post(
            f'/collection_groups/{new_group}/cards/add',
            json={'card_id': card_id},
        )
        assert add.get_json()['success'] is True

    assert _memberships(new_group) == {ember, steel}
    # Hand-picking never adds ownership rows: the pool is exactly what it was.
    assert _pool_rows(ember) == {False: 3, True: 1}
    assert _pool_rows(steel) == {False: 1}
    assert db.execute('SELECT COUNT(*) FROM user_collection').fetchone()[0] == 4

    html = client.get(f'/collection/{new_group}').get_data(as_text=True)
    assert 'Ember Bolt' in html
    assert 'Steel Guardian' in html