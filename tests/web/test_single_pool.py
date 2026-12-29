"""Ticket 04: single-pool collection storage and migration.

Seams: the schema initializer (init_db) against a throwaway database, and the
Flask test client for collection routes. Assertions are external behavior:
resulting database rows, rendered page content, and JSON payloads.
"""
import re
import sqlite3
from contextlib import closing

from magic_collector import legacy as app_module
from conftest import connect


def _install_legacy_grouped_collection():
    """Replace the pool table with the pre-ticket grouped schema."""
    with closing(connect()) as conn:
        conn.execute('DROP TABLE IF EXISTS user_collection')
        conn.execute('''
            CREATE TABLE user_collection (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                card_id TEXT,
                quantity INTEGER DEFAULT 1,
                is_foil BOOLEAN DEFAULT FALSE,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (card_id) REFERENCES cards (id),
                FOREIGN KEY (group_id) REFERENCES collection_groups (id) ON DELETE CASCADE,
                UNIQUE(group_id, card_id, is_foil)
            )
        ''')
        conn.commit()


def _legacy_quantity(group_id, card_id, quantity, is_foil=False):
    with closing(connect()) as conn:
        conn.execute(
            'INSERT INTO user_collection (group_id, card_id, quantity, is_foil) '
            'VALUES (?, ?, ?, ?)',
            (group_id, card_id, quantity, int(is_foil)),
        )
        conn.commit()


def _pool_rows(card_id):
    with closing(connect()) as conn:
        return {
            bool(is_foil): qty
            for is_foil, qty in conn.execute(
                'SELECT is_foil, quantity FROM user_collection WHERE card_id = ?',
                (card_id,),
            )
        }


def test_init_db_folds_binder_and_set_group_quantities_into_pool_summing_duplicates(seed):
    tst = seed.set('tst', 'Test Set')
    seed.set('xyz', 'Other Set')
    ember = seed.card('Ember Bolt', set_code=tst)
    tide = seed.card('Tide Caller', set_code='xyz')
    ghost = seed.card('Ghost Card', set_code=tst, collector_number='9')
    my_collection = seed.my_collection()
    binder_a = seed.binder('Binder A')
    binder_b = seed.binder('Binder B')
    binder_c = seed.binder('Binder C')
    empty_binder = seed.binder('Empty Binder')

    _install_legacy_grouped_collection()
    with closing(connect()) as conn:
        conn.execute(
            "INSERT INTO collection_groups (name, set_code) VALUES (?, ?)",
            ('Test Set', tst),
        )
        set_group = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        conn.commit()

    # Same card across the pool and three binders: quantities sum, foil split kept.
    _legacy_quantity(my_collection, ember, 1)
    _legacy_quantity(binder_a, ember, 2)
    _legacy_quantity(binder_b, ember, 3)
    _legacy_quantity(binder_c, ember, 4)
    _legacy_quantity(my_collection, ember, 1, is_foil=True)
    _legacy_quantity(binder_a, ember, 1, is_foil=True)
    # Set group rows fold in the same way as custom binders.
    _legacy_quantity(set_group, tide, 2)
    _legacy_quantity(binder_b, tide, 1)
    # Zero-quantity legacy rows must not create pool rows or memberships.
    _legacy_quantity(empty_binder, ghost, 0)

    app_module.init_db()

    # Pool holds the summed quantities per finish, one row per card and finish.
    assert _pool_rows(ember) == {False: 10, True: 2}
    assert _pool_rows(tide) == {False: 3}
    assert _pool_rows(ghost) == {}
    with closing(connect()) as conn:
        assert conn.execute('SELECT COUNT(*) FROM user_collection').fetchone()[0] == 3
        columns = [r[1] for r in conn.execute('PRAGMA table_info(user_collection)')]
        assert 'group_id' not in columns

        # Set groups stop being storage; custom binders remain as memberships.
        assert conn.execute(
            'SELECT COUNT(*) FROM collection_groups WHERE set_code IS NOT NULL'
        ).fetchone()[0] == 0
        group_names = {r[0] for r in conn.execute('SELECT name FROM collection_groups')}
        assert {'My Collection', 'Binder A', 'Binder B', 'Binder C'}.issubset(group_names)

        memberships = {
            (gid, card_id)
            for gid, card_id in conn.execute(
                'SELECT group_id, card_id FROM binder_cards'
            )
        }
        assert (binder_a, ember) in memberships
        assert (binder_b, ember) in memberships
        assert (binder_c, ember) in memberships
        assert (binder_b, tide) in memberships
        assert (empty_binder, ghost) not in memberships
        # The default pool is not a membership; set groups are not memberships.
        assert all(gid != my_collection for gid, _ in memberships)
        assert all(gid != set_group for gid, _ in memberships)


def test_init_db_migration_is_idempotent(seed):
    tst = seed.set('tst', 'Test Set')
    ember = seed.card('Ember Bolt', set_code=tst)
    binder = seed.binder('Binder A')
    my_collection = seed.my_collection()

    _install_legacy_grouped_collection()
    _legacy_quantity(my_collection, ember, 1)
    _legacy_quantity(binder, ember, 2)

    app_module.init_db()
    app_module.init_db()

    assert _pool_rows(ember) == {False: 3}
    with closing(connect()) as conn:
        assert conn.execute(
            'SELECT COUNT(*) FROM binder_cards WHERE group_id = ? AND card_id = ?',
            (binder, ember),
        ).fetchone()[0] == 1


def test_init_db_on_pool_schema_leaves_quantities_unchanged(seed):
    tst = seed.set('tst', 'Test Set')
    ember = seed.card('Ember Bolt', set_code=tst)
    seed.quantity(ember, 3)

    app_module.init_db()
    app_module.init_db()

    assert _pool_rows(ember) == {False: 3}


def test_bulk_add_to_binder_writes_pool_and_membership_without_duplicate_ownership(
    client, db, sample_data
):
    ember = sample_data.card_ids['ember']
    favorites = sample_data.binder_ids['favorites']

    resp = client.post('/bulk_add', json={
        'group_id': favorites,
        'cards': [{'card_id': ember, 'quantity': 2, 'is_foil': False}],
    })

    assert resp.status_code == 200
    assert resp.get_json()['success'] is True

    # Ember had 3 non-foil in the pool; adding 2 makes one pool row of 5.
    rows = db.execute(
        'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = 0',
        (ember,),
    ).fetchall()
    assert [r['quantity'] for r in rows] == [5]
    # The chosen binder gains membership (the card itself is stored once).
    assert db.execute(
        'SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (favorites, ember),
    ).fetchone() is not None


def test_add_set_to_collection_writes_pool_and_creates_no_set_group(client, db, seed):
    tst = seed.set('tst', 'Test Set')
    ember = seed.card('Ember Bolt', set_code=tst, collector_number='1')
    steel = seed.card('Steel Guardian', set_code=tst, collector_number='2')

    resp = client.post('/add_set_to_collection/tst')
    assert resp.status_code == 200
    assert resp.get_json()['success'] is True

    for card_id in (ember, steel):
        assert _pool_rows(card_id) == {False: 1}
    assert db.execute(
        'SELECT COUNT(*) FROM collection_groups WHERE set_code = ?', (tst,)
    ).fetchone()[0] == 0

    # Idempotent: a second add leaves existing pool copies alone.
    client.post('/add_set_to_collection/tst')
    for card_id in (ember, steel):
        assert _pool_rows(card_id) == {False: 1}


def test_sets_covered_list_is_derived_from_the_pool(client, seed):
    tst = seed.set('tst', 'Test Set')
    seed.set('xyz', 'Other Set')
    ember = seed.card('Ember Bolt', set_code=tst)
    seed.card('Tide Caller', set_code='xyz')
    seed.quantity(ember, 1)

    html = client.get('/collection').get_data(as_text=True)

    assert 'Test Set' in html
    assert 'Other Set' not in html


def test_collection_totals_and_value_come_from_the_pool_only(client, sample_data):
    html = client.get('/collection').get_data(as_text=True)
    # Pool: Ember 3 non-foil ($0.25) + 1 foil ($1.00), Steel 1 ($3.00),
    # Tide 2 ($1.50) = 7 copies, 3 unique, $7.75 total.
    assert re.search(r'7 cards · 3 unique\s+· \$7\.75', html)


def test_binder_page_shows_pool_quantity(client, seed, sample_data):
    favorites = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']
    # Tide is a Favorites member and already has 2 pool copies from sample_data;
    # add one more to the pool elsewhere and the binder must show the pool total.
    seed.quantity(tide, 1)

    html = client.get(f'/collection/{favorites}').get_data(as_text=True)

    assert 'Tide Caller' in html
    assert '>3<' in html


def test_update_quantity_from_binder_edits_pool(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']
    steel = sample_data.card_ids['steel']

    resp = client.post('/update_collection_quantity', json={
        'card_id': tide, 'quantity': 5, 'is_foil': False, 'group_id': favorites,
    })
    assert resp.get_json()['success'] is True
    assert _pool_rows(tide) == {False: 5}

    # Quantity edits change ownership only; they never add binder membership.
    client.post('/update_collection_quantity', json={
        'card_id': steel, 'quantity': 5, 'is_foil': False, 'group_id': favorites,
    })
    assert _pool_rows(steel) == {False: 5}
    assert db.execute(
        'SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (favorites, steel),
    ).fetchone() is None
    # A card with both finishes still keeps its binder membership when one
    # finish reaches zero; only clearing the last copies removes everything.
    ember = sample_data.card_ids['ember']
    favorites = sample_data.binder_ids['favorites']
    client.post(
        f'/collection_groups/{favorites}/cards/add', json={'card_id': ember}
    )
    client.post('/update_collection_quantity', json={
        'card_id': ember, 'quantity': 0, 'is_foil': False, 'group_id': favorites,
    })
    assert _pool_rows(ember) == {True: 1}
    assert db.execute(
        'SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (favorites, ember),
    ).fetchone() is not None
    client.post('/update_collection_quantity', json={
        'card_id': ember, 'quantity': 0, 'is_foil': True, 'group_id': favorites,
    })
    assert _pool_rows(ember) == {}
    assert db.execute(
        'SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (favorites, ember),
    ).fetchone() is None
    # Reducing a member's last copies to zero removes the card completely,
    # including its binder memberships.
    client.post('/update_collection_quantity', json={
        'card_id': tide, 'quantity': 0, 'is_foil': False, 'group_id': favorites,
    })
    assert _pool_rows(tide) == {}
    assert db.execute(
        'SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (favorites, tide),
    ).fetchone() is None


def test_add_to_collection_from_card_detail_with_binder_increments_pool(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']
    ember = sample_data.card_ids['ember']

    resp = client.post('/add_to_collection', json={
        'card_id': ember, 'quantity': 1, 'is_foil': False, 'group_id': favorites,
    })
    assert resp.get_json()['success'] is True
    assert resp.get_json()['non_foil_qty'] == 4

    # Incremented (not overwritten) in the pool, and added to binder membership.
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert db.execute(
        'SELECT 1 FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (favorites, ember),
    ).fetchone() is not None


def test_deleting_binder_keeps_pool_ownership(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']
    tide = sample_data.card_ids['tide']

    resp = client.post(f'/collection_groups/{favorites}/delete')
    assert resp.get_json()['success'] is True

    assert _pool_rows(tide) == {False: 2}
    assert db.execute(
        'SELECT COUNT(*) FROM binder_cards WHERE group_id = ?', (favorites,)
    ).fetchone()[0] == 0


def test_adding_deck_to_collection_writes_pool_and_binder_membership(
    client, db, sample_data
):
    ember = sample_data.card_ids['ember']
    tide = sample_data.card_ids['tide']
    steel = sample_data.card_ids['steel']
    deck_id = sample_data.deck_id

    resp = client.post(f'/deck/{deck_id}/add_to_collection')
    assert resp.get_json()['success'] is True

    # Pool holds at least the deck's counts without inflating copies already owned:
    # Ember 3 non-foil -> 4 (deck needs 4), 1 foil unchanged; Tide 2 stays 2;
    # Steel 1 stays 1.
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert _pool_rows(tide) == {False: 2}
    assert _pool_rows(steel) == {False: 1}
    group_id = resp.get_json()['group_id']
    member_card_ids = {
        r[0] for r in db.execute(
            'SELECT card_id FROM binder_cards WHERE group_id = ?', (group_id,)
        )
    }
    assert {ember, tide, steel}.issubset(member_card_ids)

    # Re-adding the same deck does not double-count ownership.
    resp = client.post(f'/deck/{deck_id}/add_to_collection')
    assert resp.get_json()['success'] is True
    assert _pool_rows(ember) == {False: 4, True: 1}
    assert _pool_rows(tide) == {False: 2}


def test_clear_collection_clears_pool_and_binder_membership(client, db, sample_data):
    favorites = sample_data.binder_ids['favorites']

    resp = client.post('/clear_collection')
    assert resp.get_json()['success'] is True

    assert db.execute('SELECT COUNT(*) FROM user_collection').fetchone()[0] == 0
    assert db.execute(
        'SELECT COUNT(*) FROM binder_cards WHERE group_id = ?', (favorites,)
    ).fetchone()[0] == 0