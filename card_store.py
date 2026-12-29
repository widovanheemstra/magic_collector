"""The one place a Scryfall card is written to the ``cards`` table.

Used by the web app (set sync, single-card refresh, deck imports) and by the
bulk loader, so every ingest path shares the same column mapping, name
normalization, history writes and 24 h price rule.
"""
import json

from card_names import normalize_card_faces, normalize_card_name
from price_freshness import prices_to_store


def save_legalities_history(cursor, card_id, legalities_data):
    """Save legalities history for a card"""
    if legalities_data and isinstance(legalities_data, dict):
        for format_name, status in legalities_data.items():
            cursor.execute('''
                INSERT INTO card_legalities_history (card_id, format_name, legality_status)
                VALUES (?, ?, ?)
            ''', (card_id, format_name, status))

def save_card_keywords(cursor, card_id, keywords):
    """Replace a card's keyword abilities in card_keywords."""
    if not card_id:
        return
    cursor.execute('DELETE FROM card_keywords WHERE card_id = ?', (card_id,))
    for keyword in keywords or []:
        name = str(keyword).strip()
        if name:
            cursor.execute(
                'INSERT OR IGNORE INTO card_keywords (card_id, keyword) VALUES (?, ?)',
                (card_id, name),
            )


def save_prices_history(cursor, card_id, prices_data):
    """Save prices history for a card"""
    if prices_data and isinstance(prices_data, dict):
        for price_type, price_value in prices_data.items():
            if price_value is not None:
                # Determine currency based on price type
                currency = 'USD' if 'usd' in price_type.lower() else 'EUR' if 'eur' in price_type.lower() else 'TIX' if 'tix' in price_type.lower() else 'Unknown'
                cursor.execute('''
                    INSERT INTO card_prices_history (card_id, price_type, price_value, currency)
                    VALUES (?, ?, ?, ?)
                ''', (card_id, price_type, str(price_value), currency))


_COLUMNS = (
    'id', 'name', 'mana_cost', 'cmc', 'type_line', 'oracle_text', 'power', 'toughness',
    'colors', 'color_identity', 'legalities', 'games', 'reserved', 'foil', 'nonfoil',
    'finishes', 'oversized', 'promo', 'reprint', 'variation', 'set_id', 'set_code',
    'set_name', 'collector_number', 'rarity', 'artist', 'border_color', 'frame',
    'full_art', 'textless', 'booster', 'story_spotlight', 'edhrec_rank', 'penny_rank',
    'prices', 'related_uris', 'purchase_uris', 'image_uris', 'card_faces',
    'prices_updated_at',
)
_UPSERT_SQL = 'INSERT OR REPLACE INTO cards ({}) VALUES ({})'.format(
    ', '.join(_COLUMNS), ', '.join('?' * len(_COLUMNS)))


def upsert_card(cursor, card_data, set_code=None):
    """Insert or replace one Scryfall card and append its history rows.

    ``set_code`` overrides the card's own ``set`` field. A card whose prices
    were refreshed less than 24 h ago keeps its stored prices (and no prices
    history row is written). Returns True when the stored prices were kept.
    """
    card_id = card_data.get('id')
    card_name = normalize_card_name(card_data.get('name', ''))
    oracle_text = card_data.get('oracle_text', '')
    mana_cost = card_data.get('mana_cost', '')
    type_line = card_data.get('type_line', '')

    faces = card_data.get('card_faces', [])
    if faces:
        faces = normalize_card_faces(faces)
        front, back = faces[0], faces[1]
        card_name = front.get('name', '') + " // " + back.get('name', '')
        oracle_text = front.get('oracle_text', '') + " \n//\n " + back.get('oracle_text', '')
        mana_cost = front.get('mana_cost', '') + "  // " + back.get('mana_cost', '')
        type_line = front.get('type_line', '') + " // " + back.get('type_line', '')
        card_faces = json.dumps(faces)
    else:
        card_faces = ''

    prices, prices_updated_at, prices_kept = prices_to_store(
        cursor, card_id, json.dumps(card_data.get('prices', {})))

    cursor.execute(_UPSERT_SQL, (
        card_id, card_name, mana_cost, card_data.get('cmc', 0), type_line,
        oracle_text, card_data.get('power'), card_data.get('toughness'),
        json.dumps(card_data.get('colors', [])),
        json.dumps(card_data.get('color_identity', [])),
        json.dumps(card_data.get('legalities', {})),
        json.dumps(card_data.get('games', [])),
        card_data.get('reserved', False), card_data.get('foil', False),
        card_data.get('nonfoil', False),
        json.dumps(card_data.get('finishes', [])),
        card_data.get('oversized', False), card_data.get('promo', False),
        card_data.get('reprint', False), card_data.get('variation', False),
        card_data.get('set_id'), set_code or card_data.get('set', ''),
        card_data.get('set_name'), card_data.get('collector_number'),
        card_data.get('rarity'), card_data.get('artist'),
        card_data.get('border_color'), card_data.get('frame'),
        card_data.get('full_art', False), card_data.get('textless', False),
        card_data.get('booster', False), card_data.get('story_spotlight', False),
        card_data.get('edhrec_rank'), card_data.get('penny_rank'),
        prices,
        json.dumps(card_data.get('related_uris', {})),
        json.dumps(card_data.get('purchase_uris', {})),
        json.dumps(card_data.get('image_uris', {})),
        card_faces, prices_updated_at,
    ))

    if card_id:
        save_legalities_history(cursor, card_id, card_data.get('legalities', {}))
        save_card_keywords(cursor, card_id, card_data.get('keywords', []))
        if not prices_kept:
            save_prices_history(cursor, card_id, card_data.get('prices', {}))
    return prices_kept
