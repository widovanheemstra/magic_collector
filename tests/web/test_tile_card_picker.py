"""Tile picker: search a card, its Scryfall art crop becomes the tile (ticket 05)."""
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command

from magic_collector import migrate

CARD_ID = '0a1b2c3d-1111-4222-8333-444455556666'
ART = f'https://cards.scryfall.io/art_crop/front/0/a/{CARD_ID}.jpg?1'
SMALL = f'https://cards.scryfall.io/small/front/0/a/{CARD_ID}.jpg?1'

STATIC = Path(__file__).resolve().parents[2] / 'src' / 'magic_collector' / 'static'
ICONS = {'android-chrome-192x192.png', 'android-chrome-512x512.png', 'apple-touch-icon.png',
         'favicon-16x16.png', 'favicon-32x32.png'}


@pytest.fixture
def art_card(seed):
    seed.set()
    seed.card('Pearled Unicorn', id=CARD_ID, artist='Rebecca Guay',
              image_uris={'art_crop': ART, 'small': SMALL})


def test_picker_search_returns_card_thumbnails_and_art_crop(client, art_card):
    results = client.get('/api/deck_add_search?scope=all&q=unicorn').get_json()['results']
    assert results[0]['name'] == 'Pearled Unicorn'
    assert results[0]['image'] == SMALL and results[0]['art_crop'] == ART


def test_picker_search_uses_first_face_of_a_double_faced_card(client, seed):
    seed.set()
    seed.card('Delver of Secrets', card_faces=[{'name': 'Delver', 'image_uris': {'art_crop': ART, 'small': SMALL}}])
    result = client.get('/api/deck_add_search?scope=all&q=delver').get_json()['results'][0]
    assert result['art_crop'] == ART and result['image'] == SMALL


def test_picking_a_card_sets_tile_and_credits_artist(client, db, art_card):
    resp = client.post('/collection_groups', data={'name': 'Unicorns', 'image_url': ART})
    assert resp.status_code in (200, 302)
    row = db.execute("SELECT id, image_url, image_card_id FROM collection_groups WHERE name = 'Unicorns'").fetchone()
    assert row['image_url'] == ART and row['image_card_id'] == CARD_ID
    assert 'Illustrated by Rebecca Guay' in client.get('/collection').get_data(as_text=True)


def test_gallery_endpoint_and_grid_are_gone(client):
    assert client.get('/api/tile_gallery_images').status_code == 404
    assert 'group_gallery' not in client.get('/collection').get_data(as_text=True)


def test_gallery_tile_urls_fall_back_to_the_default_tile(tmp_path):
    path = tmp_path / 'g.db'
    url = f'sqlite:///{path}'
    command.upgrade(migrate._config(url), '0002_tile_image_card_id')
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("INSERT INTO collection_groups (name, image_url) VALUES ('Old', '/static/group_gallery/x.jpg')")
        conn.execute("INSERT INTO collection_groups (name, image_url) VALUES ('Mine', '/static/group_images/m.png')")
        conn.commit()
    migrate.upgrade_database(url)
    with closing(sqlite3.connect(path)) as conn:
        rows = dict(conn.execute("SELECT name, image_url FROM collection_groups WHERE name IN ('Old','Mine')"))
    assert rows == {'Old': None, 'Mine': '/static/group_images/m.png'}


def _candidate_images():
    try:
        out = subprocess.run(['git', 'ls-files', '--', str(STATIC)], capture_output=True,
                             text=True, check=True, cwd=STATIC).stdout.split('\n')
        return [STATIC / p for p in out if p]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in STATIC.rglob('*') if p.is_file() and p.name != '.gitkeep']


def test_no_card_images_are_tracked_under_static():
    images = [p for p in _candidate_images()
              if p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'} and p.name not in ICONS]
    assert images == []
