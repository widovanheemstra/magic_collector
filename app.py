import hashlib
import time
import json
import sqlite3
import re
import requests
import scryfall_client
from scryfall_client import ScryfallError, ScryfallRateLimited
import os
from flask import Flask, render_template, request, jsonify, redirect, url_for, Response, stream_with_context
from urllib.parse import urlencode
from dotenv import load_dotenv

from card_names import normalize_card_name, normalize_card_faces
from price_freshness import utc_now_iso, is_price_fresh, next_refresh_at, format_next_refresh
from search_text import normalize_search_text

# Load environment variables from .env file
load_dotenv()

# MTG color symbol mapping
COLOR_SYMBOLS = {'W': 0, 'U': 1, 'B': 2, 'R': 3, 'G': 4}
COLOR_NAMES = ['White', 'Blue', 'Black', 'Red', 'Green']
COLOR_ORDER = 'WUBRG'
RARITY_ORDER = {'common': 0, 'uncommon': 1, 'rare': 2, 'mythic': 3}

app = Flask(__name__)

SUPPORTED_CURRENCIES = ('USD', 'EUR')
CURRENCY_SYMBOLS = {'USD': '$', 'EUR': '€'}
SUPPORTED_THEMES = ('light', 'dark', 'system')
DEFAULT_THEME = 'light'


def get_currency():
    """Display currency from settings, falling back to the legacy cookie (default USD)."""
    value = get_setting('currency') or request.cookies.get('currency', 'USD')
    return value if value in SUPPORTED_CURRENCIES else 'USD'


def get_theme():
    """Display theme from settings: light, dark, or system (default light)."""
    value = get_setting('theme', DEFAULT_THEME)
    return value if value in SUPPORTED_THEMES else DEFAULT_THEME


@app.context_processor
def inject_settings():
    currency = get_currency()
    return {
        'currency': currency,
        'currency_symbol': CURRENCY_SYMBOLS[currency],
        'theme': get_theme(),
    }


@app.route('/set_currency/<currency>')
def set_currency(currency):
    """Persist the display currency choice in settings (cookie kept for compatibility)."""
    currency = currency.upper()
    if currency not in SUPPORTED_CURRENCIES:
        currency = 'USD'
    set_setting('currency', currency)
    next_url = request.referrer or url_for('index')
    resp = redirect(next_url)
    resp.set_cookie('currency', currency, max_age=60 * 60 * 24 * 365)
    return resp


@app.route('/set_theme/<theme>')
def set_theme(theme):
    """Persist the display theme choice in settings and return to the referring page."""
    theme = (theme or '').lower()
    if theme not in SUPPORTED_THEMES:
        theme = DEFAULT_THEME
    set_setting('theme', theme)
    return redirect(request.referrer or url_for('index'))


# Top-level destination for each route, used to highlight the sidebar/tab bar.
NAV_ACTIVE_BY_ENDPOINT = {
    'index': 'home',
    'view_collection': 'collection',
    'view_collection_group': 'collection',
    'decks': 'decks',
    'deck_view': 'deck_builder',
    'deck_edit': 'deck_builder',
    'deck_new': 'deck_builder',
    'view_sets': 'sets',
    'view_cards_by_set': 'sets',
    'search_cards': 'search',
    'view_settings': 'settings',
}


def get_sidebar_context():
    """Navigation data for the shell: custom groups (binders) with counts for
    pickers, the default group, and collection/deck totals for sidebar badges.

    Returns a dict consumed by _sidebar.html / _tabbar.html.
    """
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    default_row = cursor.execute(
        "SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'"
    ).fetchone()
    default_group_id = default_row['id'] if default_row else None

    cursor.execute('SELECT COALESCE(SUM(quantity), 0) FROM user_collection')
    total_cards = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(DISTINCT card_id) FROM user_collection')
    total_unique = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(*) FROM decks')
    deck_count = cursor.fetchone()[0]

    cursor.execute('''
        SELECT g.id, g.name, g.image_url
        FROM collection_groups g
        WHERE g.set_code IS NULL
        ORDER BY g.name COLLATE NOCASE
    ''')
    rows = cursor.fetchall()

    def binder_counts(binder_id):
        if binder_id == default_group_id:
            return total_cards, total_unique
        return get_binder_stats(cursor, binder_id)

    binders = []
    default_binder = None
    for r in rows:
        card_count, unique_count = binder_counts(r['id'])
        item = {
            'id': r['id'],
            'name': r['name'],
            'image_url': r['image_url'],
            'card_count': card_count,
            'unique_count': unique_count,
        }
        if r['name'] == 'My Collection':
            default_binder = item
        else:
            binders.append(item)
    conn.close()

    return {
        'sidebar_binders': binders,
        'sidebar_default_binder': default_binder,
        'sidebar_total_cards': total_cards,
        'sidebar_total_unique': total_unique,
        'sidebar_deck_count': deck_count,
        'nav_active': NAV_ACTIVE_BY_ENDPOINT.get(request.endpoint, ''),
    }


@app.context_processor
def inject_navigation():
    return get_sidebar_context()

# Tile images (collection groups and decks): pre-bundled choices live in
# GALLERY_DIR (shared), user uploads are saved into their own per-entity folder.
ALLOWED_IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'gif', 'webp', 'png', 'svg'}
GALLERY_DIR = 'group_gallery'
GROUP_UPLOAD_DIR = 'group_images'
DECK_UPLOAD_DIR = 'deck_images'


def slugify(text):
    """Lowercase, hyphenated slug for use in filenames."""
    slug = re.sub(r'[^a-z0-9]+', '-', text.strip().lower()).strip('-')
    return slug or 'tile'


def save_tile_image(file_storage, upload_dir_name, entity_id, name):
    """Save an uploaded tile image under static/<upload_dir_name>.

    The filename is the entity's name slug plus its id (so a rename doesn't
    orphan the file and two entities with the same name can't collide).
    Returns the static URL, or None if the file extension isn't allowed.
    """
    ext = file_storage.filename.rsplit('.', 1)[-1].lower() if '.' in file_storage.filename else ''
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return None

    upload_dir = os.path.join(app.static_folder, upload_dir_name)
    os.makedirs(upload_dir, exist_ok=True)

    slug = f'{slugify(name)}-{entity_id}'
    # Remove any previous upload for this entity under a different extension.
    for existing in os.listdir(upload_dir):
        if existing.rsplit('.', 1)[0] == slug:
            os.remove(os.path.join(upload_dir, existing))

    filename = f'{slug}.{ext}'
    file_storage.save(os.path.join(upload_dir, filename))
    return url_for('static', filename=f'{upload_dir_name}/{filename}')


def save_group_image(file_storage, group_id, group_name):
    return save_tile_image(file_storage, GROUP_UPLOAD_DIR, group_id, group_name)


def save_deck_image(file_storage, deck_id, deck_name):
    return save_tile_image(file_storage, DECK_UPLOAD_DIR, deck_id, deck_name)


def parse_mana_cost(mana_cost, colors_json=None):
    """Parse a mana cost string and return a sort key tuple.
    
    Returns (category, color_count, unique_colors, numeric_value, display_name)
    where:
      category: 0=single_color, 1=multi_color, 2=colorless
      color_count: number of unique colors
      unique_colors: sorted list of color symbols
      numeric_value: for colorless cards, the mana cost number
      display_name: human-readable color group name
    """
    if not mana_cost:
        if colors_json:
            try:
                colors_list = json.loads(colors_json)
                if colors_list and len(colors_list) == 1:
                    color = colors_list[0]
                    return (0, 1, [color], 0, COLOR_NAMES[COLOR_SYMBOLS[color]])
            except (json.JSONDecodeError, TypeError, KeyError):
                pass
        return (2, 0, [], 0, 'Colorless')
    
    color_symbols = re.findall(r'([WUBRG])', mana_cost)
    unique_colors = sorted(set(color_symbols))
    color_count = len(unique_colors)
    
    if color_count == 1:
        color = unique_colors[0]
        return (0, 1, unique_colors, 0, COLOR_NAMES[COLOR_SYMBOLS[color]])
    elif color_count >= 2:
        display = ' + '.join(COLOR_NAMES[COLOR_SYMBOLS[c]] for c in unique_colors)
        return (1, color_count, unique_colors, 0, display)
    else:
        numeric_match = re.search(r'(\d+)', mana_cost)
        numeric_value = int(numeric_match.group(1)) if numeric_match else 0
        return (2, 0, [], numeric_value, str(numeric_value))


def sort_collection(collection, sort_mode='collector_number'):
    """Sort collection cards by the given mode.
    
    Each card entry is a tuple: (card_data..., quantity, is_foil, added_at, updated_at, price, line_total)
    card_data columns: id(0), name(1), mana_cost(2), cmc(3), type_line(4), oracle_text(5),
      power(6), toughness(7), colors(8), color_identity(9), legalities(10), games(11),
      reserved(12), foil(13), nonfoil(14), finishes(15), oversized(16), promo(17),
      reprint(18), variation(19), set_id(20), set_code(21), set_name(22),
      collector_number(23), rarity(24), artist(25), border_color(26), frame(27),
      full_art(28), textless(29), booster(30), story_spotlight(31), prices(32),
      related_uris(33), purchase_uris(34), image_uris(35), card_faces(36)
    """
    def sort_key(card):
        card_data = card[:37]
        mana_cost = card_data[2]
        colors_json = card_data[9]
        rarity = (RARITY_ORDER.get(card_data[24], 99) if card_data[24] else 99)
        collector = card_data[23] or ''
        
        # Extract numeric prefix from collector number for proper sorting
        # e.g., "A-115" -> ("A", 115), "CH1" -> ("CH", 1), "304" -> ("", 304)
        prefix_match = re.match(r'^([A-Za-z]+)-?', collector)
        if prefix_match:
            prefix = prefix_match.group(1)
            rest = collector[len(prefix):].lstrip('-')
            try:
                num = int(rest) if rest else 0
            except ValueError:
                num = 0
            collector_key = (prefix, num)
        else:
            try:
                num = int(collector) if collector else 0
                collector_key = ('', num)
            except ValueError:
                collector_key = (collector, 0)
        
        if sort_mode == 'color':
            colors_col = card_data[8]  # colors column
            cat, color_count, unique_colors, numeric_val, display = parse_mana_cost(mana_cost, colors_col)
            # Sort by: category → color_count → display_name → rarity → collector_number
            return (cat, color_count, display, rarity, collector_key, card_data[0])
        elif sort_mode == 'rarity':
            # Sort by: rarity → collector_number
            return (rarity, collector_key, card_data[0])
        else:
            # collector_number (default)
            return (collector_key, rarity, card_data[0])
    
    return sorted(collection, key=sort_key)
DATABASE = os.getenv('DATABASE', 'magic_collector.db')


def get_setting(key, default=None):
    """Read a value from the `settings` key/value table, or `default`."""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM settings WHERE key = ?', (key,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else default
    except sqlite3.OperationalError:
        # settings table not created yet (pre-migration database) — treat as unset.
        return default


def set_setting(key, value):
    """Upsert a value in the `settings` key/value table."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'INSERT INTO settings (key, value) VALUES (?, ?) '
        'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
        (key, None if value is None else str(value)),
    )
    conn.commit()
    conn.close()

# Custom Jinja2 filters
@app.template_filter('from_json')
def from_json_filter(json_string):
    """Convert JSON string to Python object"""
    if json_string:
        try:
            return json.loads(json_string)
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}

@app.template_filter('strftime')
def strftime_filter(timestamp, format_string='%Y-%m-%d %H:%M'):
    """Format timestamp string"""
    if timestamp:
        try:
            from datetime import datetime
            # Handle both string and datetime objects
            if isinstance(timestamp, str):
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            else:
                dt = timestamp
            return dt.strftime(format_string)
        except (ValueError, AttributeError):
            return str(timestamp)
    return 'N/A'

MANA_SYMBOL_RE = re.compile(r'\{([^{}]+)\}')
VALID_COLOR_CODES = tuple(COLOR_ORDER) + ('C',)


def _like_pattern(text):
    """Wrap text in %...% for LIKE, escaping backslash, % and _ wildcards."""
    escaped = str(text).replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{escaped}%'


def _wildcard_pattern(text):
    """Wrap text in *...* for an Elasticsearch wildcard query."""
    escaped = str(text).replace('\\', '\\\\').replace('*', '\\*').replace('?', '\\?')
    return f'*{escaped}*'


def _color_filter_parts(colors, color_mode):
    """Describe a color-identity filter as (included, excluded, colorless_only).

    exact mode is AND: every selected WUBRG color must be in the identity, and
    selecting C adds the requirement that the identity is empty. Commander mode
    is subset: every color NOT selected is excluded, so colorless cards (empty
    identity) fit any selection.
    """
    wubrg_colors = [color for color in colors if color != 'C']
    if color_mode == 'commander':
        return [], [color for color in COLOR_ORDER if color not in wubrg_colors], False
    return wubrg_colors, [], 'C' in colors


@app.template_filter('mana_symbols')
def mana_symbols_filter(mana_cost):
    """Render '{W}{U}{2}' as Scryfall mana-symbol SVGs (hybrid '{W/U}' -> 'WU')."""
    from markupsafe import Markup
    if not mana_cost:
        return Markup('')
    parts = MANA_SYMBOL_RE.split(mana_cost)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 0:
            if part:
                out.append(Markup.escape(part))
        else:
            sym = re.sub(r'[^0-9A-Za-z]', '', part)
            url = f'https://svgs.scryfall.io/card-symbols/{sym}.svg'
            alt_text = '{' + part + '}'
            out.append(Markup(
                f'<img src="{url}" alt="{alt_text}" class="mc-mana" loading="lazy" '
                f'width="20" height="20">'
            ))
    return Markup('').join(out) if out else Markup('')


def parse_optional(json_str):
    """Parse a JSON column into a Python object, or None."""
    if not json_str:
        return None
    try:
        return json.loads(json_str)
    except (json.JSONDecodeError, TypeError):
        return None


def card_dict_from_row(row, qty_regular=0, qty_foil=0, currency='USD', *, cursor):
    """Turn a cards-table tuple (c.*) into a dict for the collection views,
    with resolved images, faces and prices for both finishes (with twin fallback)."""
    image_uris = parse_optional(row[37])
    card_faces = parse_optional(row[38])
    price = price_with_fallback(cursor, row[1], row[34], False, currency)
    price_foil = price_with_fallback(cursor, row[1], row[34], True, currency)
    line_regular = (price * qty_regular) if price else 0
    line_foil = (price_foil * qty_foil) if price_foil else 0
    return {
        'id': row[0], 'name': row[1], 'mana_cost': row[2], 'cmc': row[3],
        'type_line': row[4], 'oracle_text': row[5], 'power': row[6], 'toughness': row[7],
        'colors': row[8], 'color_identity': row[9], 'legalities': row[10],
        'set_code': row[21], 'set_name': row[22], 'collector_number': row[23],
        'rarity': row[24], 'artist': row[25],
        'image_uris': image_uris, 'card_faces': card_faces,
        'qty_regular': qty_regular, 'qty_foil': qty_foil,
        'price': price, 'price_foil': price_foil,
        'line_total': line_regular + line_foil,
    }


def _collector_key(card):
    """Sort key by collector number (numeric when possible, then raw string)."""
    num = card['collector_number'] or ''
    m = re.match(r'(\d+)', num)
    return (int(m.group(1)) if m else 0, num)


def sort_binder_cards(cards, mode):
    """Sort card dicts by collector_number (default), color, rarity, or price."""
    if mode == 'price':
        return sorted(cards, key=lambda c: (c['line_total'] or 0), reverse=True)
    if mode == 'color':
        def color_key(c):
            colors = parse_optional(c['colors']) or []
            base = _collector_key(c)
            if len(colors) == 1:
                return (0, COLOR_SYMBOLS.get(colors[0], 99), base)
            if len(colors) > 1:
                return (1, 0, base)
            return (2, 0, base)
        return sorted(cards, key=color_key)
    if mode == 'rarity':
        return sorted(cards, key=lambda c: (RARITY_ORDER.get(c['rarity'], 9), _collector_key(c)))
    return sorted(cards, key=_collector_key)

def init_db():
    """Initialize the database with required tables"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Create sets table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sets (
            id TEXT PRIMARY KEY,
            code TEXT UNIQUE,
            name TEXT,
            set_type TEXT,
            released_at TEXT,
            block_code TEXT,
            block TEXT,
            parent_set_code TEXT,
            card_count INTEGER,
            digital BOOLEAN,
            foil_only BOOLEAN,
            nonfoil_only BOOLEAN,
            scryfall_uri TEXT,
            uri TEXT,
            icon_svg_uri TEXT,
            search_uri TEXT,
            printed_size INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create cards table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cards (
            id TEXT PRIMARY KEY,
            name TEXT,
            mana_cost TEXT,
            cmc REAL,
            type_line TEXT,
            oracle_text TEXT,
            power TEXT,
            toughness TEXT,
            colors TEXT,
            color_identity TEXT,
            legalities TEXT,
            games TEXT,
            reserved BOOLEAN,
            foil BOOLEAN,
            nonfoil BOOLEAN,
            finishes TEXT,
            oversized BOOLEAN,
            promo BOOLEAN,
            reprint BOOLEAN,
            variation BOOLEAN,
            set_id TEXT,
            set_code TEXT,
            set_name TEXT,
            collector_number TEXT,
            rarity TEXT,
            artist TEXT,
            border_color TEXT,
            frame TEXT,
            full_art BOOLEAN,
            textless BOOLEAN,
            booster BOOLEAN,
            story_spotlight BOOLEAN,
            edhrec_rank INTEGER,
            penny_rank INTEGER,
            prices TEXT,
            related_uris TEXT,
            purchase_uris TEXT,
            image_uris TEXT,
            card_faces TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (set_id) REFERENCES sets (id)
        )
    ''')
    
    # Card keyword abilities (used by the structured abilities search field).
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS card_keywords (
            card_id TEXT NOT NULL,
            keyword TEXT NOT NULL,
            PRIMARY KEY (card_id, keyword),
            FOREIGN KEY (card_id) REFERENCES cards (id)
        )
    ''')

    # Create card_legalities_history table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS card_legalities_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id TEXT,
            format_name TEXT,
            legality_status TEXT,
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (card_id) REFERENCES cards (id)
        )
    ''')
    
    # Create card_prices_history table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS card_prices_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id TEXT,
            price_type TEXT,
            price_value TEXT,
            currency TEXT,
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (card_id) REFERENCES cards (id)
        )
    ''')
    
    # Create user_collection table (the single pool of owned cards).
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_collection (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id TEXT,
            quantity INTEGER DEFAULT 1,
            is_foil BOOLEAN DEFAULT FALSE,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (card_id) REFERENCES cards (id),
            UNIQUE(card_id, is_foil)
        )
    ''')
    
    # Create decks table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS decks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            format TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create deck_cards table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS deck_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deck_id INTEGER,
            card_name TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            is_sideboard BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (deck_id) REFERENCES decks (id) ON DELETE CASCADE
        )
    ''')
    
    # Add card_faces column if it doesn't exist (migration for existing databases)
    try:
        cursor.execute('ALTER TABLE cards ADD COLUMN card_faces TEXT')
    except sqlite3.OperationalError:
        # Column already exists, ignore
        pass

    # Add prices_updated_at column (24 h price refresh rule; NULL = never refreshed)
    try:
        cursor.execute('ALTER TABLE cards ADD COLUMN prices_updated_at TEXT')
    except sqlite3.OperationalError:
        pass

    # Add image_url column to decks if it doesn't exist (migration for existing databases)
    try:
        cursor.execute('ALTER TABLE decks ADD COLUMN image_url TEXT')
    except sqlite3.OperationalError:
        # Column already exists, ignore
        pass

    # Add image_card_id column to decks if it doesn't exist (cover art pinning)
    try:
        cursor.execute('ALTER TABLE decks ADD COLUMN image_card_id TEXT')
    except sqlite3.OperationalError:
        # Column already exists, ignore
        pass

    # Collection groups: binders (set_code null). My Collection is the default
    # binder; set groups are no longer storage.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS collection_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            image_url TEXT,
            set_code TEXT UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (set_code) REFERENCES sets (code)
        )
    ''')

    # Ensure the default "My Collection" group exists (id captured for migration below).
    cursor.execute("SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'")
    row = cursor.fetchone()
    if row:
        default_group_id = row[0]
    else:
        cursor.execute("INSERT INTO collection_groups (name) VALUES ('My Collection')")
        default_group_id = cursor.lastrowid

    # Binder membership: binders reference pool cards, never their own quantities.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS binder_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            card_id TEXT NOT NULL,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (group_id) REFERENCES collection_groups (id) ON DELETE CASCADE,
            FOREIGN KEY (card_id) REFERENCES cards (id),
            UNIQUE(group_id, card_id)
        )
    ''')

    # One-time migration from the legacy grouped schema (user_collection had
    # group_id): fold every binder and set-group quantity row into the pool,
    # summing duplicates per card and finish. Idempotent: after the rebuild the
    # table has no group_id, so a second run does nothing.
    cursor.execute("PRAGMA table_info(user_collection)")
    uc_cols = [r[1] for r in cursor.fetchall()]
    if 'group_id' in uc_cols:
        # Preserve custom-binder membership (not the pool, not set groups).
        cursor.execute('''
            INSERT OR IGNORE INTO binder_cards (group_id, card_id, added_at)
            SELECT uc.group_id, uc.card_id, MIN(uc.added_at)
            FROM user_collection uc
            JOIN collection_groups g ON g.id = uc.group_id
            JOIN (
                SELECT card_id
                FROM user_collection
                WHERE card_id IS NOT NULL
                GROUP BY card_id
                HAVING SUM(quantity) > 0
            ) owned ON owned.card_id = uc.card_id
            WHERE g.set_code IS NULL AND g.id != ? AND uc.card_id IS NOT NULL
            GROUP BY uc.group_id, uc.card_id
        ''', (default_group_id,))
        cursor.execute('''
            CREATE TABLE user_collection_pool (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_id TEXT,
                quantity INTEGER DEFAULT 1,
                is_foil BOOLEAN DEFAULT FALSE,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (card_id) REFERENCES cards (id),
                UNIQUE(card_id, is_foil)
            )
        ''')
        cursor.execute('''
            INSERT INTO user_collection_pool (card_id, quantity, is_foil, added_at, updated_at)
            SELECT card_id, SUM(quantity), is_foil, MIN(added_at), MAX(updated_at)
            FROM user_collection
            WHERE card_id IS NOT NULL
            GROUP BY card_id, is_foil
            HAVING SUM(quantity) > 0
        ''')
        cursor.execute('DROP TABLE user_collection')
        cursor.execute('ALTER TABLE user_collection_pool RENAME TO user_collection')
        # Set groups stopped being storage; their rows now live in the pool.
        cursor.execute('DELETE FROM collection_groups WHERE set_code IS NOT NULL')

    # Key/value app settings (display currency, theme, default group, sync state).
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')

    # Indexes for hot lookup paths (cards by name, deck_cards by deck, etc.)
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cards_name ON cards (name)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cards_set_id ON cards (set_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_deck_cards_deck_id ON deck_cards (deck_id)')
    cursor.execute('DROP INDEX IF EXISTS idx_user_collection_group_id')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_collection_card_id ON user_collection (card_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_binder_cards_group_id ON binder_cards (group_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_binder_cards_card_id ON binder_cards (card_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_card_legalities_history_card_id ON card_legalities_history (card_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_card_prices_history_card_id ON card_prices_history (card_id)')

    conn.commit()
    conn.close()



def get_scryfall_sets():
    """Fetch all sets from Scryfall API"""
    try:
        response = scryfall_client.request('GET', '/sets')
        response.raise_for_status()
        return response.json()
    except ScryfallRateLimited:
        raise
    except (requests.RequestException, ScryfallError) as e:
        print(f"Error fetching sets: {e}")
        return None

def get_cards_by_set(set_code):
    """Fetch cards for a specific set from Scryfall API"""
    try:
        url = f'/cards/search?q=set:{set_code}'
        all_cards = []
        
        while url:
            response = scryfall_client.request('GET', url)
            response.raise_for_status()
            data = response.json()
            all_cards.extend(data.get('data', []))
            
            # Check if there are more pages
            if data.get('has_more'):
                url = data.get('next_page')
            else:
                url = None
                
        return all_cards
    except ScryfallRateLimited:
        raise
    except (requests.RequestException, ScryfallError) as e:
        print(f"Error fetching cards for set {set_code}: {e}")
        return []

def get_card_from_scryfall(card_id):
    """Fetch a specific card from Scryfall API by ID"""
    try:
        response = scryfall_client.request('GET', f'/cards/{card_id}')
        response.raise_for_status()
        return response.json()
    except requests.HTTPError as e:
        # Removed cards (e.g. Arena "A-" cards) return 404; callers fall back gracefully.
        if getattr(e.response, 'status_code', None) != 404:
            print(f"Error fetching card {card_id} from Scryfall: {e}")
        return None
    except ScryfallRateLimited:
        raise
    except (requests.RequestException, ScryfallError) as e:
        print(f"Error fetching card {card_id} from Scryfall: {e}")
        return None

def store_sets(sets_data):
    """Store sets data in the database"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    for set_data in sets_data:
        cursor.execute('''
            INSERT OR REPLACE INTO sets (
                id, code, name, set_type, released_at, block_code, block,
                parent_set_code, card_count, digital, foil_only, nonfoil_only,
                scryfall_uri, uri, icon_svg_uri, search_uri, printed_size
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            set_data.get('id'),
            set_data.get('code'),
            set_data.get('name'),
            set_data.get('set_type'),
            set_data.get('released_at'),
            set_data.get('block_code'),
            set_data.get('block'),
            set_data.get('parent_set_code'),
            set_data.get('card_count'),
            set_data.get('digital', False),
            set_data.get('foil_only', False),
            set_data.get('nonfoil_only', False),
            set_data.get('scryfall_uri'),
            set_data.get('uri'),
            set_data.get('icon_svg_uri'),
            set_data.get('search_uri'),
            set_data.get('printed_size')
        ))
    
    conn.commit()
    conn.close()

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

def get_default_group_id():
    """Return the id of the default 'My Collection' group (created in init_db)."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'")
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def _is_custom_binder(cursor, group_id):
    """True when group_id is a custom binder (not My Collection, not a set group)."""
    if group_id is None:
        return False
    default_row = cursor.execute(
        "SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'"
    ).fetchone()
    if not default_row or group_id == default_row[0]:
        return False
    row = cursor.execute(
        'SELECT 1 FROM collection_groups WHERE id = ? AND set_code IS NULL', (group_id,)
    ).fetchone()
    return bool(row)


def _touch_group(cursor, group_id):
    if group_id is None:
        row = cursor.execute(
            "SELECT id FROM collection_groups WHERE set_code IS NULL AND name = 'My Collection'"
        ).fetchone()
        group_id = row[0] if row else None
    if group_id is not None:
        cursor.execute(
            'UPDATE collection_groups SET updated_at = CURRENT_TIMESTAMP WHERE id = ?',
            (group_id,),
        )


def add_binder_membership(cursor, group_id, card_id):
    """Record that a card belongs to a binder. Ownership stays in the pool."""
    if not _is_custom_binder(cursor, group_id):
        return
    cursor.execute(
        'INSERT OR IGNORE INTO binder_cards (group_id, card_id) VALUES (?, ?)',
        (group_id, card_id),
    )


def remove_binder_membership(cursor, group_id, card_id):
    """Remove a card from a binder without touching ownership in the pool."""
    if not _is_custom_binder(cursor, group_id):
        return
    cursor.execute(
        'DELETE FROM binder_cards WHERE group_id = ? AND card_id = ?',
        (group_id, card_id),
    )


def get_collection_quantity(card_id, is_foil=False):
    """Pool quantity of a card for one finish."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = ?',
        (card_id, is_foil),
    )
    result = cursor.fetchone()
    conn.close()
    return (result[0] if result else 0) or 0


def get_binder_stats(cursor, group_id):
    """Pool copy total and unique-card count for a binder's members."""
    row = cursor.execute('''
        SELECT COALESCE(SUM(uc.quantity), 0), COUNT(DISTINCT bc.card_id)
        FROM binder_cards bc
        JOIN user_collection uc ON uc.card_id = bc.card_id
        WHERE bc.group_id = ?
    ''', (group_id,)).fetchone()
    return row[0], row[1]


def get_binder_owned_rows(cursor, group_id):
    """(name, prices, quantity, is_foil) pool rows for a binder's members."""
    return cursor.execute('''
        SELECT c.name, c.prices, uc.quantity, uc.is_foil
        FROM binder_cards bc
        JOIN user_collection uc ON uc.card_id = bc.card_id
        JOIN cards c ON c.id = uc.card_id
        WHERE bc.group_id = ?
    ''', (group_id,)).fetchall()


def get_collection_totals(card_id):
    """Both foil and non-foil pool quantities for a card."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'SELECT is_foil, quantity FROM user_collection WHERE card_id = ?',
        (card_id,),
    )
    results = cursor.fetchall()
    conn.close()

    non_foil = 0
    foil = 0
    for is_foil, quantity in results:
        if is_foil:
            foil = quantity
        else:
            non_foil = quantity
    return non_foil, foil


def _add_to_collection_cursor(cursor, card_id, quantity, is_foil=False, group_id=None):
    """Increment a card's pool quantity on an open transaction."""
    row = cursor.execute(
        'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = ?',
        (card_id, is_foil),
    ).fetchone()
    if row:
        cursor.execute(
            'UPDATE user_collection SET quantity = ?, updated_at = CURRENT_TIMESTAMP '
            'WHERE card_id = ? AND is_foil = ?',
            (row[0] + quantity, card_id, is_foil),
        )
    else:
        cursor.execute(
            'INSERT INTO user_collection (card_id, quantity, is_foil) VALUES (?, ?, ?)',
            (card_id, quantity, is_foil),
        )
    add_binder_membership(cursor, group_id, card_id)
    _touch_group(cursor, group_id)


def add_to_collection(card_id, quantity, is_foil=False, group_id=None):
    """Increment a card's quantity in the pool.

    When group_id names a custom binder, also add the card to that binder's
    membership; ownership itself is always recorded once in the pool.
    """
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    _add_to_collection_cursor(cursor, card_id, quantity, is_foil, group_id)
    conn.commit()
    conn.close()
    return True


def _ensure_minimum_in_collection(cursor, card_id, min_quantity=1, is_foil=False,
                                   group_id=None):
    """Ensure the pool holds at least min_quantity without inflating repeats."""
    row = cursor.execute(
        'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = ?',
        (card_id, is_foil),
    ).fetchone()
    if row:
        if row[0] < min_quantity:
            cursor.execute(
                'UPDATE user_collection SET quantity = ?, updated_at = CURRENT_TIMESTAMP '
                'WHERE card_id = ? AND is_foil = ?',
                (min_quantity, card_id, is_foil),
            )
    else:
        cursor.execute(
            'INSERT INTO user_collection (card_id, quantity, is_foil) VALUES (?, ?, ?)',
            (card_id, min_quantity, is_foil),
        )
    add_binder_membership(cursor, group_id, card_id)
    _touch_group(cursor, group_id)


def ensure_in_collection(card_id, is_foil=False, min_quantity=1):
    """Insert at min_quantity only if absent. Used for idempotent 'add full set'."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'INSERT OR IGNORE INTO user_collection (card_id, quantity, is_foil) VALUES (?, ?, ?)',
        (card_id, min_quantity, is_foil),
    )
    inserted = cursor.rowcount > 0
    if inserted:
        _touch_group(cursor, None)
    conn.commit()
    conn.close()
    return inserted


def delete_card_completely(cursor, card_id):
    """Remove a card's entire ownership and every binder membership."""
    group_ids = [row[0] for row in cursor.execute(
        'SELECT DISTINCT group_id FROM binder_cards WHERE card_id = ?', (card_id,)
    ).fetchall()]
    cursor.execute('DELETE FROM user_collection WHERE card_id = ?', (card_id,))
    cursor.execute('DELETE FROM binder_cards WHERE card_id = ?', (card_id,))
    for group_id in group_ids:
        _touch_group(cursor, group_id)
    _touch_group(cursor, None)


def update_collection_quantity(card_id, quantity, is_foil=False, group_id=None):
    """Set the exact pool quantity of a card; quantity<=0 removes the row.

    Quantity edits change ownership only and never add or remove binder
    membership, except when the card has no copies left in either finish:
    then it is completely removed from the collection, including binders.
    """
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    if quantity <= 0:
        cursor.execute(
            'DELETE FROM user_collection WHERE card_id = ? AND is_foil = ?',
            (card_id, is_foil),
        )
        remaining = cursor.execute(
            'SELECT 1 FROM user_collection WHERE card_id = ? LIMIT 1', (card_id,)
        ).fetchone()
        if remaining is None:
            delete_card_completely(cursor, card_id)
        else:
            _touch_group(cursor, group_id)
        conn.commit()
        conn.close()
        return 0
    cursor.execute(
        'INSERT INTO user_collection (card_id, quantity, is_foil, updated_at) '
        'VALUES (?, ?, ?, CURRENT_TIMESTAMP) '
        'ON CONFLICT(card_id, is_foil) DO UPDATE SET '
        'quantity = excluded.quantity, updated_at = CURRENT_TIMESTAMP',
        (card_id, quantity, is_foil),
    )
    _touch_group(cursor, group_id)
    conn.commit()
    conn.close()
    return quantity

def price_from_json(prices_json, is_foil=False, currency='USD'):
    """Extract the appropriate price from a prices JSON blob (foil/non-foil, USD/EUR)."""
    if not prices_json:
        return None
    currency_key = 'eur' if currency == 'EUR' else 'usd'
    try:
        prices = json.loads(prices_json)
        if is_foil:
            # For foil cards, try the foil price first, then fall back to non-foil
            price = prices.get(f'{currency_key}_foil') or prices.get(currency_key)
        else:
            price = prices.get(currency_key)
        return float(price) if price else None
    except (json.JSONDecodeError, ValueError, TypeError):
        return None


def get_card_price(card_data, is_foil=False, currency='USD'):
    """Extract the appropriate price from card data based on foil status and currency (USD/EUR)"""
    if not card_data or not card_data[34]:  # prices field is at index 34
        return None
    return price_from_json(card_data[34], is_foil, currency)


def resolve_card_price(own_prices_json, twin_prices_json=None, is_foil=False, currency='USD'):
    """Price from the card's own prices, falling back to its normalized twin's price.

    Arena rebalanced ("A-") cards have blank prices; once their names are
    normalized they share a name with the paper twin, whose prices fill in.
    """
    price = price_from_json(own_prices_json, is_foil, currency)
    if price is None and twin_prices_json:
        price = price_from_json(twin_prices_json, is_foil, currency)
    return price


def price_with_fallback(cursor, card_name, prices_json, is_foil=False, currency='USD'):
    """Resolve a card's price; when its own prices are null, use the
    normalized twin's (another card with the same normalized name that has a price)."""
    price = resolve_card_price(prices_json, None, is_foil, currency)
    normalized_name = normalize_card_name(card_name) if card_name else None
    if price is not None or not normalized_name:
        return price
    cursor.execute('''
        SELECT prices FROM cards
        WHERE name = ? AND prices IS NOT NULL AND prices != ''
        ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC
    ''', (normalized_name,))
    for (twin_prices,) in cursor.fetchall():
        if twin_prices == prices_json:
            continue  # the card's own row
        price = resolve_card_price(prices_json, twin_prices, is_foil, currency)
        if price is not None:
            return price
    return None

def store_cards(cards_data, set_code):
    """Store cards data in the database"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    for card_data in cards_data:
        # Convert complex fields to JSON strings
        legalities = json.dumps(card_data.get('legalities', {}))
        games = json.dumps(card_data.get('games', []))
        finishes = json.dumps(card_data.get('finishes', []))
        prices = json.dumps(card_data.get('prices', {}))
        related_uris = json.dumps(card_data.get('related_uris', {}))
        purchase_uris = json.dumps(card_data.get('purchase_uris', {}))
        image_uris = json.dumps(card_data.get('image_uris', {}))
        colors = json.dumps(card_data.get('colors', []))
        color_identity = json.dumps(card_data.get('color_identity', []))
        
        card_name = normalize_card_name(card_data.get('name', ''))
        card_oracle_text = card_data.get('oracle_text', '')
        mana_cost = card_data.get('mana_cost', '')
        type_line = card_data.get('type_line', '')


        # Handle card_faces data - store as JSON for better parsing
        card_faces_data = card_data.get('card_faces', [])
        if card_faces_data:
            card_faces_data = normalize_card_faces(card_faces_data)
            card_name = card_faces_data[0].get('name', '') + " // " + card_faces_data[1].get('name', '') 
            card_oracle_text = card_faces_data[0].get('oracle_text', '') + " \n//\n " + card_faces_data[1].get('oracle_text', '') 
            mana_cost = card_faces_data[0].get('mana_cost', '') + "  // " + card_faces_data[1].get('mana_cost', '') 
            type_line = card_faces_data[0].get('type_line', '') + " // " + card_faces_data[1].get('type_line', '') 

            # Store card_faces as JSON for better parsing
            card_faces = json.dumps(card_faces_data)
        else:
            # No card_faces data, store as empty string
            card_faces = ''
        
        cursor.execute('''
            INSERT OR REPLACE INTO cards (
                id, name, mana_cost, cmc, type_line, oracle_text, power, toughness,
                colors, color_identity, legalities, games, reserved, foil, nonfoil,
                finishes, oversized, promo, reprint, variation, set_id, set_code,
                set_name, collector_number, rarity, artist, border_color, frame,
                full_art, textless, booster, story_spotlight, edhrec_rank, penny_rank,
                prices, related_uris, purchase_uris, image_uris, card_faces,
                prices_updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            card_data.get('id'),
            card_name,
            mana_cost,
            card_data.get('cmc'),
            type_line,
            card_oracle_text,
            card_data.get('power'),
            card_data.get('toughness'),
            colors,
            color_identity,
            legalities,
            games,
            card_data.get('reserved', False),
            card_data.get('foil', False),
            card_data.get('nonfoil', False),
            finishes,
            card_data.get('oversized', False),
            card_data.get('promo', False),
            card_data.get('reprint', False),
            card_data.get('variation', False),
            card_data.get('set_id'),
            set_code,
            card_data.get('set_name'),
            card_data.get('collector_number'),
            card_data.get('rarity'),
            card_data.get('artist'),
            card_data.get('border_color'),
            card_data.get('frame'),
            card_data.get('full_art', False),
            card_data.get('textless', False),
            card_data.get('booster', False),
            card_data.get('story_spotlight', False),
            card_data.get('edhrec_rank'),
            card_data.get('penny_rank'),
            prices,
            related_uris,
            purchase_uris,
            image_uris,
            card_faces,
            utc_now_iso()
        ))
        
        # Save legalities, keywords and prices history
        card_id = card_data.get('id')
        if card_id:
            save_legalities_history(cursor, card_id, card_data.get('legalities', {}))
            save_card_keywords(cursor, card_id, card_data.get('keywords', []))
            save_prices_history(cursor, card_id, card_data.get('prices', {}))
    
    conn.commit()
    conn.close()

@app.route('/favicon.ico')
def favicon():
    """Serve the favicon for browsers that request it at the site root."""
    return app.send_static_file('favicon.ico')

@app.route('/')
def index():
    """Home overview: collection stats, binders, recent additions and recent sets."""
    currency = get_currency()
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT COALESCE(SUM(quantity), 0) FROM user_collection')
        total_cards = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(DISTINCT card_id) FROM user_collection')
        total_unique = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM decks')
        deck_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM cards')
        db_cards = cursor.fetchone()[0]

        # Collection value across every binder and both finishes.
        total_value = 0.0
        cursor.execute('''
            SELECT c.name, c.prices, uc.is_foil, SUM(uc.quantity)
            FROM user_collection uc JOIN cards c ON c.id = uc.card_id
            GROUP BY uc.card_id, uc.is_foil
        ''')
        for card_name, prices, is_foil, qty in cursor.fetchall():
            price = price_with_fallback(cursor, card_name, prices, bool(is_foil), currency)
            if price:
                total_value += price * qty

        # Most recent additions (keeps the visual commit order stable).
        cursor.execute('''
            SELECT c.*, uc.updated_at FROM user_collection uc
            JOIN cards c ON c.id = uc.card_id
            ORDER BY uc.updated_at DESC, uc.id DESC
            LIMIT 8
        ''')
        recent_rows = cursor.fetchall()
        recent_cards = [card_dict_from_row(r, 0, 0, currency, cursor=cursor) for r in recent_rows]

        cursor.execute('''
            SELECT s.code, s.name, s.released_at, s.icon_svg_uri,
                   (SELECT COUNT(*) FROM cards c WHERE c.set_code = s.code) AS synced_count
            FROM sets s
            ORDER BY s.released_at DESC, s.name
            LIMIT 6
        ''')
        recent_sets = [{
            'code': code, 'name': name, 'released_at': released_at,
            'icon_svg_uri': icon_svg_uri, 'synced_count': synced_count,
        } for code, name, released_at, icon_svg_uri, synced_count in cursor.fetchall()]
    finally:
        conn.close()

    return render_template('index.html', total_cards=total_cards,
                           total_unique=total_unique, deck_count=deck_count,
                           db_cards=db_cards, total_value=total_value,
                           recent_cards=recent_cards, recent_sets=recent_sets)

@app.route('/sets')
def view_sets():
    """View all sets with owned/synced stats."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM sets ORDER BY released_at DESC')
    raw_sets = cursor.fetchall()

    cursor.execute('''
        SELECT c.set_code, COUNT(DISTINCT c.id) AS owned_unique,
               COALESCE(SUM(uc.quantity), 0) AS owned_qty
        FROM user_collection uc JOIN cards c ON c.id = uc.card_id
        GROUP BY c.set_code
    ''')
    owned_map = {code: (unique, qty) for code, unique, qty in cursor.fetchall()}
    cursor.execute('SELECT set_code, COUNT(*) FROM cards GROUP BY set_code')
    synced_map = dict(cursor.fetchall())
    types = sorted({s[3] for s in raw_sets if s[3]})
    conn.close()

    sets = []
    for s in raw_sets:
        owned_unique, owned_qty = owned_map.get(s[1], (0, 0))
        sets.append({
            'id': s[0], 'code': s[1], 'name': s[2], 'set_type': s[3],
            'released_at': s[4], 'card_count': s[8], 'icon_svg_uri': s[14],
            'foil_only': s[10], 'digital': s[9],
            'owned_unique': owned_unique, 'owned_qty': owned_qty,
            'synced': synced_map.get(s[1], 0),
        })
    return render_template('sets.html', sets=sets, set_types=types)

@app.route('/cards/<set_code>')
def view_cards_by_set(set_code):
    """View cards for a specific set, with per-card ownership and sorting."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM sets WHERE code = ?', (set_code,))
    s = cursor.fetchone()
    if not s:
        conn.close()
        return redirect(url_for('view_sets'))
    currency = get_currency()

    cursor.execute('''
        SELECT c.*,
               COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity ELSE 0 END), 0) AS qty_regular,
               COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity ELSE 0 END), 0) AS qty_foil
        FROM cards c
        LEFT JOIN user_collection uc ON uc.card_id = c.id
        WHERE c.set_code = ?
        GROUP BY c.id
    ''', (set_code,))
    cards = [card_dict_from_row(row, row[-2], row[-1], currency, cursor=cursor) for row in cursor.fetchall()]
    conn.close()

    sort_mode = request.args.get('sort', 'collector')
    if sort_mode not in ('collector', 'name', 'price'):
        sort_mode = 'collector'
    if sort_mode == 'name':
        cards.sort(key=lambda c: c['name'].lower())
    elif sort_mode == 'price':
        cards.sort(key=lambda c: c['price'] or 0, reverse=True)
    else:
        cards.sort(key=_collector_key)

    total_owned = sum(c['qty_regular'] + c['qty_foil'] for c in cards)
    if request.args.get('owned'):
        cards = [c for c in cards if c['qty_regular'] + c['qty_foil'] > 0]

    set_info = {
        'code': s[1], 'name': s[2], 'set_type': s[3], 'released_at': s[4],
        'card_count': s[8], 'icon_svg_uri': s[14], 'digital': s[9],
        'foil_only': s[10], 'nonfoil_only': s[11], 'printed_size': s[16],
    }
    total_owned = sum(c['qty_regular'] + c['qty_foil'] for c in cards)
    return render_template('cards.html', set_info=set_info, cards=cards,
                           total_owned=total_owned, sort_mode=sort_mode)

@app.route('/card/<card_id>')
def view_card_detail(card_id):
    """View detailed information for a specific card"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Get card details
    cursor.execute('SELECT * FROM cards WHERE id = ?', (card_id,))
    card = cursor.fetchone()
    
    # Get set info for this card
    if card:
        cursor.execute('SELECT * FROM sets WHERE code = ?', (card[21],))  # set_code is at index 21
        set_info = cursor.fetchone()
    else:
        set_info = None
    
    # Get collection quantities (both foil and non-foil)
    if card:
        non_foil_qty, foil_qty = get_collection_totals(card_id)
    else:
        non_foil_qty, foil_qty = 0, 0

    currency = get_currency()

    # Ownership lives in the single pool; binders are membership views.
    groups_owned = []
    if card and (non_foil_qty or foil_qty):
        default_id = get_default_group_id()
        cursor.execute('SELECT name FROM collection_groups WHERE id = ?', (default_id,))
        default_row = cursor.fetchone()
        groups_owned.append({
            'group_id': default_id,
            'group_name': default_row[0] if default_row else 'My Collection',
            'regular': non_foil_qty,
            'foil': foil_qty,
        })

    # All binder groups (custom groups + the default group) for the "Add to" select.
    cursor.execute('''
        SELECT g.id, g.name FROM collection_groups g
        WHERE g.set_code IS NULL
        ORDER BY (g.name = 'My Collection') DESC, g.name COLLATE NOCASE
    ''')
    add_groups = [{'id': g_id, 'name': g_name} for g_id, g_name in cursor.fetchall()]

    # Custom binders this owned printing can be hand-picked into (membership
    # only — picking a card never changes its pool quantity).
    binder_picks = []
    if card and (non_foil_qty or foil_qty):
        default_id = get_default_group_id()
        cursor.execute('''
            SELECT g.id, g.name,
                   EXISTS(SELECT 1 FROM binder_cards bc
                          WHERE bc.group_id = g.id AND bc.card_id = ?) AS member
            FROM collection_groups g
            WHERE g.set_code IS NULL AND g.id != ?
            ORDER BY g.name COLLATE NOCASE
        ''', (card_id, default_id))
        binder_picks = [
            {'id': g_id, 'name': g_name, 'member': bool(member)}
            for g_id, g_name, member in cursor.fetchall()
        ]

    # Decks that use this card name (any printing), with main/side totals.
    decks_used = []
    if card:
        card_name = card[1]
        cursor.execute('''
            SELECT d.id, d.name, dc.is_sideboard, COALESCE(SUM(dc.quantity), 0)
            FROM deck_cards dc JOIN decks d ON d.id = dc.deck_id
            WHERE dc.card_name = ?
            GROUP BY d.id, dc.is_sideboard
        ''', (card_name,))
        deck_totals = {}
        for d_id, d_name, is_sideboard, qty in cursor.fetchall():
            entry = deck_totals.setdefault(d_id, {'id': d_id, 'name': d_name, 'main': 0, 'side': 0})
            if is_sideboard:
                entry['side'] = qty
            else:
                entry['main'] = qty
        # Copies owned by this name across the whole collection (any printing, both finishes).
        cursor.execute('''
            SELECT COALESCE(SUM(uc.quantity), 0)
            FROM user_collection uc JOIN cards c ON c.id = uc.card_id
            WHERE c.name = ?
        ''', (card_name,))
        owned_by_name = cursor.fetchone()[0]
        total_required = sum(d['main'] + d['side'] for d in deck_totals.values())
        decks_used = []
        for d in deck_totals.values():
            required = d['main'] + d['side']
            d['owned'] = min(required, owned_by_name)
            d['owned_total'] = owned_by_name
            d['shares'] = total_required > owned_by_name
            decks_used.append(d)

    # Other printings of the same card (same name, different sets) with owned state + price.
    other_printings = []
    if card:
        card_name = card[1]
        cursor.execute('''
            SELECT c.id, c.name, c.set_code, c.collector_number, c.image_uris, c.rarity,
                   c.prices, s.name as set_name, s.released_at
            FROM cards c
            JOIN sets s ON c.set_code = s.code
            WHERE c.name = ? AND c.id != ?
            ORDER BY s.released_at DESC
        ''', (card_name, card_id))
        for row in cursor.fetchall():
            nf, f = get_collection_totals(row[0])
            previous_price = price_with_fallback(cursor, row[1], row[6], False, currency)
            other_printings.append({
                'id': row[0], 'name': row[1], 'set_code': row[2],
                'collector_number': row[3], 'image_uris': parse_optional(row[4]),
                'rarity': row[5], 'set_name': row[7], 'released_at': row[8],
                'owned_total': nf + f, 'non_foil_qty': nf, 'foil_qty': f,
                'price': previous_price,
            })

    # Legal formats (chips) + the count of non-legal formats.
    legal_formats = []
    non_legal_formats = []
    if card:
        legalities = parse_optional(card[10]) or {}
        format_order = ['standard', 'pioneer', 'modern', 'legacy', 'vintage', 'commander',
                        'pauper', 'penny', 'brawl', 'future', 'historic', 'gladiator',
                        'premodern', 'predh', 'alchemy', 'explorer', 'duel', 'oldschool']
        for fmt in format_order:
            status = legalities.get(fmt)
            if not status:
                continue
            if status == 'legal':
                legal_formats.append(fmt)
            else:
                non_legal_formats.append((fmt, status))

    # Prices for the three-cell price strip (both currencies).
    prices_blob = card[34] if card else None
    card_name = card[1] if card else None
    prices_strip = {
        'eur': price_with_fallback(cursor, card_name, prices_blob, False, 'EUR'),
        'eur_foil': price_with_fallback(cursor, card_name, prices_blob, True, 'EUR'),
        'usd': price_with_fallback(cursor, card_name, prices_blob, False, 'USD'),
    }

    # Check if this is a double-sided card and get card_faces data
    card_faces_data = None
    if card and card[38]:  # card_faces field is at index 38
        try:
            # Try to parse as JSON first (new format)
            card_faces_data = json.loads(card[38])
        except (json.JSONDecodeError, TypeError):
            # Fallback for old format - try to parse the old string format
            card_faces_string = card[38]
            if card_faces_string and ' // ' in card_faces_string:
                # Split the faces and create a simple structure for the template
                face_strings = card_faces_string.split(' // ')
                card_faces_data = []
                for i, face_string in enumerate(face_strings):
                    # Parse the face string format: "Name (Type) |IMG:url"
                    image_url = None
                    if ' |IMG:' in face_string:
                        name_type, image_url = face_string.split(' |IMG:', 1)
                    else:
                        name_type = face_string
                    
                    # Extract name and type from "Name (Type)"
                    if ' (' in name_type and name_type.endswith(')'):
                        name = name_type.split(' (')[0]
                        type_line = name_type.split(' (')[1][:-1]  # Remove closing parenthesis
                    else:
                        name = name_type
                        type_line = ''
                    
                    # Create image_uris structure if we have an image URL
                    image_uris = None
                    if image_url:
                        image_uris = {'normal': image_url, 'large': image_url}
                    
                    card_faces_data.append({
                        'name': name,
                        'type_line': type_line,
                        'oracle_text': '',  # We don't store oracle text in the old format
                        'image_uris': image_uris
                    })
    
    conn.close()

    # Determine the "back" target based on where the card was opened from.
    # Originating pages pass a `from` query parameter (plus the relevant id).
    back_url = None
    back_label = None
    from_page = request.args.get('from')
    if from_page == 'collection' and request.args.get('group_id'):
        back_url = url_for('view_collection_group', group_id=request.args.get('group_id'))
        back_label = 'Back to Collection'
    elif from_page == 'deck' and request.args.get('deck_id'):
        back_url = url_for('deck_view', deck_id=request.args.get('deck_id'))
        back_label = 'Back to Deck'
    elif from_page == 'set' and request.args.get('set_code'):
        back_url = url_for('view_cards_by_set', set_code=request.args.get('set_code'))
        back_label = 'Back to Set'

    # Fallback to the card's own set when no origin was provided.
    if not back_url and set_info:
        back_url = url_for('view_cards_by_set', set_code=set_info[1])
        back_label = 'Back to Set'

    scryfall_uri = None
    if card:
        try:
            scryfall_uri = (parse_optional(card[35]) or {}).get('scryfall')
        except Exception:
            scryfall_uri = None
        if not scryfall_uri:
            scryfall_uri = f'https://scryfall.com/cards/{card[21]}/{card[23]}'

    return render_template('card_detail.html',
                           card=card, set_info=set_info,
                           non_foil_qty=non_foil_qty, foil_qty=foil_qty,
                           card_faces_data=card_faces_data,
                           other_printings=other_printings,
                           groups_owned=groups_owned, add_groups=add_groups,
                           binder_picks=binder_picks,
                           decks_used=decks_used,
                           legal_formats=legal_formats, non_legal_formats=non_legal_formats,
                           prices_strip=prices_strip, scryfall_uri=scryfall_uri,
                           back_url=back_url, back_label=back_label)

@app.route('/add_to_collection', methods=['POST'])
def add_to_collection_route():
    """Add cards to collection"""
    data = request.get_json()
    card_id = data.get('card_id')
    quantity = int(data.get('quantity', 1))
    is_foil = data.get('is_foil', False)
    group_id = data.get('group_id')
    
    if not card_id or quantity <= 0:
        return jsonify({'success': False, 'message': 'Invalid card ID or quantity'})
    
    try:
        add_to_collection(card_id, quantity, is_foil, group_id=group_id)
        non_foil_qty, foil_qty = get_collection_totals(card_id)
        return jsonify({
            'success': True, 
            'message': f'Added {quantity} {"foil" if is_foil else "non-foil"} card(s) to collection',
            'non_foil_qty': non_foil_qty,
            'foil_qty': foil_qty
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error adding to collection: {str(e)}'})

@app.route('/update_collection_quantity', methods=['POST'])
def update_collection_quantity_route():
    """Update the exact quantity of a card in collection"""
    data = request.get_json()
    card_id = data.get('card_id')
    quantity = int(data.get('quantity', 0))
    is_foil = data.get('is_foil', False)
    group_id = data.get('group_id')

    if not card_id:
        return jsonify({'success': False, 'message': 'Invalid card ID'})

    try:
        new_quantity = update_collection_quantity(card_id, quantity, is_foil, group_id=group_id)
        non_foil_qty, foil_qty = get_collection_totals(card_id)
        return jsonify({
            'success': True,
            'message': f'Updated {"foil" if is_foil else "non-foil"} quantity to {new_quantity}',
            'new_quantity': new_quantity,
            'non_foil_qty': non_foil_qty,
            'foil_qty': foil_qty,
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error updating collection: {str(e)}'})

@app.route('/clear_collection', methods=['POST'])
def clear_collection_route():
    """Clear all cards from the user's collection"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Get count before clearing
        cursor.execute('SELECT COUNT(*) FROM user_collection')
        count_before = cursor.fetchone()[0]
        
        # Clear all collection entries and binder membership.
        cursor.execute('DELETE FROM user_collection')
        cursor.execute('DELETE FROM binder_cards')

        # Every binder just changed; refresh their recency stamps.
        cursor.execute('UPDATE collection_groups SET updated_at = CURRENT_TIMESTAMP')

        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': f'Successfully cleared {count_before} cards from collection'
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error clearing collection: {str(e)}'})

@app.route('/update_collection_prices', methods=['POST'])
def update_collection_prices():
    """Update prices and legality for all cards in the collection.

    Streams newline-delimited JSON events so the page can show how many cards
    have been updated so far. Each line is a ``progress`` event, an ``error``
    event (list of ``{card, reason}`` entries), or a final ``done`` event that
    also carries the full ``error_details`` list.
    """
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()

    # Get all unique card IDs from the collection
    cursor.execute('''
        SELECT DISTINCT uc.card_id, c.prices_updated_at
        FROM user_collection uc LEFT JOIN cards c ON c.id = uc.card_id
    ''')
    all_rows = cursor.fetchall()
    # Scryfall updates prices once a day: skip cards refreshed less than 24 h ago.
    fresh_stamps = [ts for _, ts in all_rows if is_price_fresh(ts)]
    card_ids = [cid for cid, ts in all_rows if not is_price_fresh(ts)]
    skipped = len(fresh_stamps)
    total = len(card_ids)

    def generate():
        updated_count = 0
        error_count = 0
        all_errors = []

        # Card ids alone mean nothing to a user; resolve display names (per batch,
        # to stay well under SQLite's bound-parameter limit) so every error event
        # can name the card it happened to.
        name_map = {}

        def label(card_id):
            return name_map.get(card_id) or card_id

        def classify(exc):
            """Map an exception to a short, human-readable error reason."""
            if isinstance(exc, ScryfallRateLimited):
                return 'Scryfall is rate limiting us (HTTP 429); stopped. Try again later'
            if isinstance(exc, requests.exceptions.Timeout):
                return 'Request timed out after 30s'
            if isinstance(exc, requests.exceptions.HTTPError):
                status = getattr(exc.response, 'status_code', None)
                return (f'Scryfall returned HTTP {status}' if status
                        else 'Scryfall API HTTP error')
            if isinstance(exc, (requests.exceptions.RequestException, ScryfallError)):
                return 'Network error: could not reach Scryfall'
            return f'Unexpected error: {exc}'

        if not card_ids:
            conn.close()
            if skipped:
                message = ('Prices are up to date. Next refresh possible after '
                           + format_next_refresh(next_refresh_at(fresh_stamps)) + '.')
            else:
                message = 'No cards in collection to update'
            yield json.dumps({
                'type': 'done', 'success': bool(skipped), 'total': 0,
                'updated': 0, 'errors': 0, 'skipped': skipped, 'error_details': [],
                'message': message
            }) + '\n'
            return

        yield json.dumps({
            'type': 'progress', 'updated': 0, 'errors': 0, 'total': total
        }) + '\n'

        # Scryfall's bulk endpoint accepts up to 75 identifiers per request,
        # so batch the lookups instead of one HTTP request per card.
        for i in range(0, total, 75):
            batch = card_ids[i:i + 75]
            batch_errors = []
            cursor.execute(
                'SELECT id, name FROM cards WHERE id IN (%s)'
                % ','.join('?' * len(batch)),
                batch
            )
            name_map.update(dict(cursor.fetchall()))
            try:
                response = scryfall_client.request(
                    'POST', '/cards/collection',
                    json={'identifiers': [{'id': cid} for cid in batch]},
                )
                response.raise_for_status()
                result = response.json()

                for card_data in result.get('data', []):
                    prices = json.dumps(card_data.get('prices', {}))
                    legalities = json.dumps(card_data.get('legalities', {}))

                    cursor.execute('''
                        UPDATE cards
                        SET prices = ?, legalities = ?, prices_updated_at = ?
                        WHERE id = ?
                    ''', (prices, legalities, utc_now_iso(), card_data.get('id')))
                    updated_count += 1

                # Any identifiers Scryfall couldn't resolve are reported here.
                not_found = result.get('not_found', [])
                for identifier in not_found:
                    cid = identifier.get('id') if isinstance(identifier, dict) else None
                    batch_errors.append({
                        'card': label(cid) if cid else str(identifier),
                        'reason': 'Card not found on Scryfall (deleted or invalid ID)',
                    })
                error_count += len(not_found)
                conn.commit()

            except Exception as e:
                reason = classify(e)
                print(f"Error updating batch starting at {i}: {reason}")
                error_count += len(batch)
                batch_errors.extend(
                    {'card': label(cid), 'reason': reason} for cid in batch
                )
                if isinstance(e, ScryfallRateLimited):
                    # Stop the whole run: report the rest as skipped, not retried.
                    rest = card_ids[i + 75:]
                    error_count += len(rest)
                    batch_errors.extend(
                        {'card': label(cid), 'reason': reason} for cid in rest
                    )
                    all_errors.extend(batch_errors)
                    yield json.dumps({'type': 'error', 'errors': batch_errors}) + '\n'
                    break

            all_errors.extend(batch_errors)
            if batch_errors:
                yield json.dumps({
                    'type': 'error', 'errors': batch_errors
                }) + '\n'

            yield json.dumps({
                'type': 'progress', 'updated': updated_count,
                'errors': error_count, 'total': total
            }) + '\n'

        conn.close()
        if error_count:
            message = (f'Updated prices and legality for {updated_count} cards. '
                       f'{error_count} cards had errors.')
        else:
            message = f'Updated prices and legality for {updated_count} cards.'
        if skipped:
            message += f' {skipped} cards skipped (prices refreshed less than 24 h ago).'
        yield json.dumps({
            'type': 'done', 'success': error_count == 0, 'total': total,
            'updated': updated_count, 'errors': error_count,
            'skipped': skipped, 'error_details': all_errors,
            'message': message
        }) + '\n'

    return Response(stream_with_context(generate()), mimetype='application/x-ndjson')

@app.route('/collection')
def view_collection():
    """Collection overview: binders (custom groups), the By-set table, and an
    'All cards' flat grid (toggle via ?view=cards). Counts and values come
    from the single pool only."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    currency = get_currency()
    view_mode = request.args.get('view', 'groups')
    if view_mode not in ('groups', 'cards'):
        view_mode = 'groups'

    default_group_id = get_default_group_id()

    # Header stats across the single pool.
    cursor.execute('SELECT COALESCE(SUM(quantity), 0) FROM user_collection')
    total_cards = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(DISTINCT c.name) FROM user_collection uc JOIN cards c ON c.id = uc.card_id')
    total_unique = cursor.fetchone()[0]

    def rows_value(rows):
        value = 0.0
        for card_name, prices_json, qty, is_foil in rows:
            price = price_with_fallback(cursor, card_name, prices_json, bool(is_foil), currency)
            if price and qty:
                value += price * qty
        return value

    cursor.execute('''
        SELECT c.name, c.prices, uc.quantity, uc.is_foil
        FROM user_collection uc JOIN cards c ON c.id = uc.card_id
    ''')
    pool_value = rows_value(cursor.fetchall())

    binders = []
    set_rows = []
    all_cards = []
    total_collection_value = pool_value

    if view_mode == 'groups':
        cursor.execute('''
            SELECT g.id, g.name, g.image_url
            FROM collection_groups g
            WHERE g.set_code IS NULL
            ORDER BY g.updated_at DESC
        ''')
        for g_id, name, image_url in cursor.fetchall():
            if g_id == default_group_id:
                total_qty, unique_count, value = total_cards, total_unique, pool_value
            else:
                total_qty, unique_count = get_binder_stats(cursor, g_id)
                value = rows_value(get_binder_owned_rows(cursor, g_id))
            binders.append({
                'id': g_id, 'name': name, 'image_url': image_url,
                'unique_count': unique_count, 'total_qty': total_qty, 'value': value,
            })

        # By-set table: sets covered, derived from the pool only.
        cursor.execute('''
            SELECT c.set_code, s.name, s.icon_svg_uri, s.released_at, s.card_count,
                   COUNT(DISTINCT c.id) AS owned_unique,
                   COALESCE(SUM(uc.quantity), 0) AS owned_qty
            FROM user_collection uc
            JOIN cards c ON c.id = uc.card_id
            JOIN sets s ON s.code = c.set_code
            GROUP BY c.set_code
            ORDER BY owned_qty DESC
        ''')
        for code, name, icon, released, card_count, owned_unique, owned_qty in cursor.fetchall():
            cursor.execute('''
                SELECT c.name, c.prices, uc.quantity, uc.is_foil
                FROM user_collection uc JOIN cards c ON c.id = uc.card_id
                WHERE c.set_code = ?
            ''', (code,))
            value = rows_value(cursor.fetchall())
            set_rows.append({
                'code': code, 'name': name, 'icon_svg_uri': icon,
                'released_at': released, 'card_count': card_count,
                'owned_unique': owned_unique, 'owned_qty': owned_qty, 'value': value,
            })
    else:
        cursor.execute('''
            SELECT c.*,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity ELSE 0 END), 0) AS qty_regular,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity ELSE 0 END), 0) AS qty_foil
            FROM user_collection uc JOIN cards c ON c.id = uc.card_id
            GROUP BY c.id
            ORDER BY c.name, c.collector_number
        ''')
        for row in cursor.fetchall():
            all_cards.append(card_dict_from_row(row, row[-2], row[-1], currency, cursor=cursor))
        total_collection_value = sum(c['line_total'] for c in all_cards)

    conn.close()
    show_all_binders = request.args.get('binders') == 'all'
    return render_template('collection.html',
                           binders=binders, binders_all=show_all_binders,
                           set_rows=set_rows, all_cards=all_cards,
                           view_mode=view_mode,
                           total_cards=total_cards, total_unique=total_unique,
                           total_collection_value=total_collection_value,
                           default_group_id=default_group_id)

@app.route('/collection/<int:group_id>')
def view_collection_group(group_id):
    """Show all cards in a single collection group (binder)."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT g.id, g.name, g.image_url, g.set_code, s.icon_svg_uri
        FROM collection_groups g
        LEFT JOIN sets s ON s.code = g.set_code
        WHERE g.id = ?
    ''', (group_id,))
    g_row = cursor.fetchone()
    if not g_row:
        conn.close()
        return redirect(url_for('view_collection'))

    currency = get_currency()
    default_group_id = get_default_group_id()
    is_default = g_row[0] == default_group_id
    if is_default:
        # My Collection is the pool itself.
        cursor.execute('''
            SELECT c.*,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity ELSE 0 END), 0) AS qty_regular,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity ELSE 0 END), 0) AS qty_foil
            FROM user_collection uc JOIN cards c ON uc.card_id = c.id
            GROUP BY c.id
        ''')
    else:
        # A binder is a view over the pool: membership selects cards, the pool
        # supplies the quantities.
        cursor.execute('''
            SELECT c.*,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity ELSE 0 END), 0) AS qty_regular,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity ELSE 0 END), 0) AS qty_foil
            FROM binder_cards bc
            JOIN user_collection uc ON uc.card_id = bc.card_id
            JOIN cards c ON uc.card_id = c.id
            WHERE bc.group_id = ?
            GROUP BY c.id
        ''', (group_id,))
    cards = [card_dict_from_row(row, row[-2], row[-1], currency, cursor=cursor) for row in cursor.fetchall()]
    conn.close()

    total_unique = len(cards)
    total_qty = sum(c['qty_regular'] + c['qty_foil'] for c in cards)
    total_value = sum(c['line_total'] for c in cards)

    sort_mode = request.args.get('sort', 'collector_number')
    if sort_mode not in ('collector_number', 'color', 'rarity', 'price'):
        sort_mode = 'collector_number'
    cards = sort_binder_cards(cards, sort_mode)

    view_style = request.args.get('view', 'grid')
    if view_style not in ('grid', 'list'):
        view_style = 'grid'

    group = {
        'id': g_row[0],
        'name': g_row[1],
        'image_url': g_row[2] or g_row[4],
        'set_code': g_row[3],
        'is_default': is_default,
    }
    return render_template('group_detail.html',
                            group=group,
                            cards=cards,
                            total_unique=total_unique,
                            total_qty=total_qty,
                            total_collection_value=total_value,
                            sort_mode=sort_mode,
                            view_style=view_style)

@app.route('/collection/<int:group_id>/make_deck')
def make_deck_from_group(group_id):
    """Create a deck pre-filled with the binder's cards (by card name, quantities summed)."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    default_group_id = get_default_group_id()
    cursor.execute('SELECT name FROM collection_groups WHERE id = ?', (group_id,))
    g = cursor.fetchone()
    if not g:
        conn.close()
        return redirect(url_for('view_collection'))
    if group_id == default_group_id:
        cursor.execute('''
            SELECT c.name, SUM(uc.quantity) AS total, MAX(c.image_uris) AS image_uris
            FROM user_collection uc JOIN cards c ON c.id = uc.card_id
            GROUP BY c.name
        ''')
    else:
        cursor.execute('''
            SELECT c.name, SUM(uc.quantity) AS total, MAX(c.image_uris) AS image_uris
            FROM binder_cards bc
            JOIN user_collection uc ON uc.card_id = bc.card_id
            JOIN cards c ON c.id = uc.card_id
            WHERE bc.group_id = ?
            GROUP BY c.name
        ''', (group_id,))
    rows = cursor.fetchall()
    if not rows:
        conn.close()
        return redirect(url_for('view_collection_group', group_id=group_id))

    image_url = None
    for _, _, image_uris in rows:
        parsed = parse_optional(image_uris)
        if parsed and (parsed.get('normal') or parsed.get('large')):
            image_url = parsed.get('normal') or parsed.get('large')
            break

    cursor.execute(
        'INSERT INTO decks (name, description, format, image_url) VALUES (?, ?, ?, ?)',
        (f"Deck: {g[0]}", f'Created from the "{g[0]}" binder.', None, image_url),
    )
    deck_id = cursor.lastrowid
    cursor.executemany(
        'INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) VALUES (?, ?, ?, ?)',
        [(deck_id, name, qty, 0) for name, qty, _ in rows],
    )
    conn.commit()
    conn.close()
    return redirect(url_for('deck_view', deck_id=deck_id))

_ES_STATE = {'client': None, 'index': None, 'checked': 0.0}

def es_search_backend():
    """Return (client, index) when Elasticsearch is reachable, else (None, None).

    Availability is cached for 60 seconds so /search doesn't ping ES on every request;
    a local Elasticsearch cluster is optional (see create_elk_index.py).
    """
    if time.time() - _ES_STATE['checked'] < 60:
        return _ES_STATE['client'], _ES_STATE['index']
    client = None
    index = None
    try:
        import elasticsearch
        host = os.getenv('ELASTICSEARCH_HOST', 'localhost')
        port = int(os.getenv('ELASTICSEARCH_PORT', 9200))
        index = os.getenv('ELASTICSEARCH_INDEX', 'mtg_cards')
        user = os.getenv('ELASTICSEARCH_USER')
        password = os.getenv('ELASTICSEARCH_PASSWORD')
        use_ssl = os.getenv('ELASTICSEARCH_USE_SSL', 'false').lower() == 'true'
        verify_certs = os.getenv('ELASTICSEARCH_VERIFY_CERTS', 'true').lower() == 'true'
        protocol = 'https' if use_ssl else 'http'
        cfg = {'hosts': [f'{protocol}://{host}:{port}'], 'request_timeout': 3,
               'max_retries': 1, 'retry_on_timeout': False}
        if user and password:
            cfg['basic_auth'] = (user, password)
        if use_ssl and not verify_certs:
            cfg['verify_certs'] = False
            cfg['ssl_show_warn'] = False
        candidate = elasticsearch.Elasticsearch(**cfg)
        if candidate.ping():
            client = candidate
        else:
            index = None
    except Exception as exc:
        print(f'[search] Elasticsearch unavailable: {exc}')
        index = None
    _ES_STATE['client'] = client
    _ES_STATE['index'] = index if client else None
    _ES_STATE['checked'] = time.time()
    return _ES_STATE['client'], _ES_STATE['index']


def run_card_search(args, per_page=60):
    """Run the advanced card search for a request-args-like mapping.

    Returns the parsed filters, results and paging info shared by the /search
    page and the deck builder's advanced-search panel.
    """
    query = args.get('q', '').strip()
    card_name = (args.get('card_name') or args.get('name') or '').strip()
    card_text = (args.get('text') or '').strip()
    card_type = (args.get('type') or '').strip()
    abilities = (args.get('abilities') or '').strip()

    sets = []
    for raw in args.getlist('set'):
        for token in re.split(r'[,\s]+', raw.strip().lower()):
            if token and token not in sets:
                sets.append(token)

    rarities = []
    for raw in args.getlist('rarity'):
        for token in re.split(r'[,\s]+', raw.strip().lower()):
            if token in RARITY_ORDER and token not in rarities:
                rarities.append(token)
    cmc_raw = (args.get('cmc') or '').strip()
    price_min_raw = (args.get('price_min') or '').strip()
    price_max_raw = (args.get('price_max') or '').strip()
    owned = args.get('owned') == '1'

    color_mode = (args.get('color_mode') or 'exact').strip().lower()
    if color_mode in ('commander', 'any'):
        color_mode = 'commander'
    elif color_mode != 'exact':
        color_mode = 'exact'

    raw_colors = args.getlist('colors')
    if not raw_colors and args.get('colors'):
        raw_colors = args['colors'].replace(',', ' ').split()
    colors = []
    for raw in raw_colors:
        for token in re.split(r'[,\s]+', raw.strip()):
            code = token.upper()
            if code == 'COLORLESS':
                code = 'C'
            if code in VALID_COLOR_CODES and code not in colors:
                colors.append(code)

    page = max(1, args.get('page', 1, type=int))
    per_page = 60

    try:
        cmc = float(cmc_raw) if cmc_raw else None
    except ValueError:
        cmc = None
    try:
        price_min = float(price_min_raw) if price_min_raw else None
    except ValueError:
        price_min = None
    try:
        price_max = float(price_max_raw) if price_max_raw else None
    except ValueError:
        price_max = None

    currency = get_currency()
    price_key = 'eur' if currency == 'EUR' else 'usd'
    price_foil_key = f'{price_key}_foil'

    # Keep filter state for pagination links.
    def filters_qs(**overrides):
        base = {}
        if card_name:
            base['name'] = card_name
        if card_text:
            base['text'] = card_text
        if card_type:
            base['type'] = card_type
        if abilities:
            base['abilities'] = abilities
        base.update({
            'q': query, 'set': ','.join(sets), 'rarity': ','.join(rarities),
            'colors': ','.join(colors), 'cmc': cmc_raw,
            'price_min': price_min_raw, 'price_max': price_max_raw,
            'owned': '1' if owned else '',
        })
        if color_mode != 'exact':
            base['color_mode'] = color_mode
        base.update({k: v for k, v in overrides.items() if v is not None})
        return urlencode({k: v for k, v in base.items() if v not in (None, '')})

    results = []
    total_results = 0
    engine = 'SQLite'

    included_colors, excluded_colors, require_colorless = _color_filter_parts(colors, color_mode)

    use_es_client, es_index = es_search_backend()
    if use_es_client and not owned:
        try:
            must = []
            must_not = []
            if query:
                must.append({'multi_match': {'query': query, 'fields': ['name^3', 'type_line', 'oracle_text']}})
            if sets:
                if len(sets) == 1:
                    must.append({'term': {'set_code': sets[0]}})
                else:
                    must.append({'terms': {'set_code': sets}})
            if rarities:
                if len(rarities) == 1:
                    must.append({'term': {'rarity': rarities[0]}})
                else:
                    must.append({'terms': {'rarity': rarities}})
            if cmc is not None:
                must.append({'term': {'cmc': cmc}})
            if card_name:
                must.append({'wildcard': {'name.keyword': {
                    'value': _wildcard_pattern(card_name), 'case_insensitive': True,
                }}})
            if card_text:
                must.append({'wildcard': {'oracle_text_search': {
                    'value': _wildcard_pattern(normalize_search_text(card_text)),
                }}})
            if card_type:
                must.append({'wildcard': {'type_line.keyword': {
                    'value': _wildcard_pattern(card_type), 'case_insensitive': True,
                }}})
            if abilities:
                ability_pattern = _wildcard_pattern(normalize_search_text(abilities))
                keyword_match = {'wildcard': {'keywords': {
                    'value': ability_pattern, 'case_insensitive': True,
                }}}
                # Legacy documents without keywords still fall back to oracle text.
                oracle_fallback = {'bool': {
                    'must': [{'wildcard': {'oracle_text_search': {'value': ability_pattern}}}],
                    'must_not': [{'exists': {'field': 'keywords'}}],
                }}
                must.append({'bool': {
                    'should': [keyword_match, oracle_fallback],
                    'minimum_should_match': 1,
                }})
            for color in included_colors:
                must.append({'term': {'color_identity': color}})
            for color in excluded_colors:
                must_not.append({'term': {'color_identity': color}})
            if require_colorless:
                must_not.append({'exists': {'field': 'color_identity'}})
            if price_min is not None or price_max is not None:
                rng = {}
                if price_min is not None:
                    rng['gte'] = price_min
                if price_max is not None:
                    rng['lte'] = price_max
                must.append({'range': {f'prices.{price_key}': rng}})

            if must or must_not:
                bool_query = {'must': must}
                if must_not:
                    bool_query['must_not'] = must_not
                es_query = {'bool': bool_query}
            else:
                es_query = {'match_all': {}}

            body = {'query': es_query,
                    'from': (page - 1) * per_page, 'size': per_page}
            if not query:
                body['sort'] = [{'name.keyword': {'order': 'asc'}}]

            resp = use_es_client.search(index=es_index, body=body)
            total_results = int(resp['hits']['total']['value'])
            hits = resp['hits']['hits']

            # Owned quantities for the returned ids, from SQLite.
            ids = [h['_source'].get('id') for h in hits if h.get('_source', {}).get('id')]
            qty_map = {}
            if ids:
                ph = ','.join('?' for _ in ids)
                conn = sqlite3.connect(DATABASE)
                cur = conn.cursor()
                cur.execute(
                    f'SELECT card_id, is_foil, SUM(quantity) FROM user_collection '
                    f'WHERE card_id IN ({ph}) GROUP BY card_id, is_foil', ids)
                for cid, is_foil, qty in cur.fetchall():
                    key = (cid, is_foil)
                    qty_map[key] = qty
                conn.close()

            for h in hits:
                s = h['_source']
                prices = s.get('prices') or {}
                price = prices.get(price_key)
                price_foil = prices.get(price_foil_key)
                nf = qty_map.get((s.get('id'), 0), 0)
                f = qty_map.get((s.get('id'), 1), 0)
                es_img = s.get('image_uris') or {}
                img_dict = es_img if any(es_img.get(k) for k in ('small', 'normal', 'large')) else None
                results.append({
                    'id': s.get('id'), 'name': s.get('name', ''),
                    'mana_cost': s.get('mana_cost'), 'cmc': s.get('cmc'),
                    'type_line': s.get('type_line', ''), 'oracle_text': s.get('oracle_text', ''),
                    'power': s.get('power'), 'toughness': s.get('toughness'),
                    'rarity': s.get('rarity'), 'collector_number': s.get('collector_number'),
                    'set_code': s.get('set_code'), 'set_name': s.get('set_name'),
                    'image_uris': img_dict,
                    'card_faces': s.get('card_faces') or [],
                    'qty_regular': nf, 'qty_foil': f,
                    'price': price, 'price_foil': price_foil,
                    'line_total': (price or 0) * nf + (price_foil or 0) * f,
                })
            # Null-priced "A-" cards fall back to their normalized twin's price.
            if any(r['price'] is None or r['price_foil'] is None for r in results):
                fb_conn = sqlite3.connect(DATABASE)
                fb_cur = fb_conn.cursor()
                for r in results:
                    if r['price'] is None:
                        r['price'] = price_with_fallback(fb_cur, r['name'], None, False, currency)
                    if r['price_foil'] is None:
                        r['price_foil'] = price_with_fallback(fb_cur, r['name'], None, True, currency)
                    r['line_total'] = ((r['price'] or 0) * r['qty_regular']
                                       + (r['price_foil'] or 0) * r['qty_foil'])
                fb_conn.close()
            engine = 'Elasticsearch'
        except Exception as exc:
            print(f'[search] ES query failed, falling back to SQLite: {exc}')
            results = []

    # SQLite fallback (also used when `owned` is set or ES is unavailable).
    if use_es_client and engine == 'Elasticsearch':
        pass
    else:
        conn = sqlite3.connect(DATABASE)
        conn.create_function('mc_norm_text', 1, normalize_search_text)
        cursor = conn.cursor()

        conds = []
        params = []
        if query:
            like = f'%{query}%'
            conds.append('(c.name LIKE ? OR c.type_line LIKE ? OR c.oracle_text LIKE ?)')
            params += [like, like, like]
        if sets:
            placeholders = ','.join('?' for _ in sets)
            conds.append(f'c.set_code IN ({placeholders})')
            params += sets
        if rarities:
            placeholders = ','.join('?' for _ in rarities)
            conds.append(f'c.rarity IN ({placeholders})')
            params += rarities
        if cmc is not None:
            conds.append('c.cmc = ?')
            params.append(cmc)
        if card_name:
            conds.append("c.name LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(card_name))
        if card_text:
            conds.append("mc_norm_text(c.oracle_text) LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(normalize_search_text(card_text)))
        if card_type:
            conds.append("c.type_line LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(card_type))
        if abilities:
            pattern = _like_pattern(normalize_search_text(abilities))
            conds.append(
                "(EXISTS (SELECT 1 FROM card_keywords k "
                "WHERE k.card_id = c.id AND k.keyword LIKE ? ESCAPE '\\') "
                "OR (NOT EXISTS (SELECT 1 FROM card_keywords k WHERE k.card_id = c.id) "
                "AND mc_norm_text(c.oracle_text) LIKE ? ESCAPE '\\'))"
            )
            params += [pattern, pattern]
        for color in included_colors:
            conds.append('c.color_identity LIKE ?')
            params.append(f'%"{color}"%')
        for color in excluded_colors:
            conds.append("COALESCE(c.color_identity, '[]') NOT LIKE ?")
            params.append(f'%"{color}"%')
        if require_colorless:
            conds.append('COALESCE(json_array_length(c.color_identity), 0) = 0')
        if owned:
            conds.append('EXISTS (SELECT 1 FROM user_collection x WHERE x.card_id = c.id)')
        if price_min is not None:
            # Prices are stored as JSON strings; CAST so the numeric bound
            # compares numerically (text sorts above every number in SQLite).
            conds.append(f"CAST(json_extract(c.prices, '$.{price_key}') AS REAL) >= ?")
            params.append(price_min)
        if price_max is not None:
            conds.append(f"CAST(json_extract(c.prices, '$.{price_key}') AS REAL) <= ?")
            params.append(price_max)

        where = ('WHERE ' + ' AND '.join(conds)) if conds else ''
        cursor.execute(f'SELECT COUNT(*) FROM cards c {where}', params)
        total_results = cursor.fetchone()[0]

        offset = (page - 1) * per_page
        cursor.execute(f'''
            SELECT c.*,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity END), 0) AS nf,
                   COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity END), 0) AS f
            FROM cards c
            LEFT JOIN user_collection uc ON uc.card_id = c.id
            {where}
            GROUP BY c.id
            ORDER BY c.name COLLATE NOCASE
            LIMIT ? OFFSET ?
        ''', params + [per_page, offset])
        rows = cursor.fetchall()
        results = [card_dict_from_row(row, row[-2], row[-1], currency, cursor=cursor) for row in rows]
        conn.close()

    total_pages = max(1, (total_results + per_page - 1) // per_page) if total_results else 1
    page = min(page, total_pages)
    return {
        'query': query, 'card_name': card_name, 'card_text': card_text,
        'card_type': card_type, 'abilities': abilities, 'sets': sets,
        'rarities': rarities, 'colors': colors, 'color_mode': color_mode,
        'cmc_raw': cmc_raw, 'price_min_raw': price_min_raw,
        'price_max_raw': price_max_raw, 'owned': owned, 'page': page,
        'per_page': per_page, 'total_pages': total_pages,
        'total_results': total_results, 'results': results, 'engine': engine,
        'filters_qs': filters_qs,
    }


@app.route('/search')
def search_cards():
    """Advanced search: free text + structured fields + filters, powered by
    Elasticsearch when it is reachable and by SQLite otherwise. The `owned`
    filter forces SQLite because it only applies to cards already in the local
    collection."""
    res = run_card_search(request.args)
    query = res['query']
    card_name = res['card_name']
    card_text = res['card_text']
    card_type = res['card_type']
    abilities = res['abilities']
    sets = res['sets']
    rarities = res['rarities']
    colors = res['colors']
    color_mode = res['color_mode']
    cmc_raw = res['cmc_raw']
    price_min_raw = res['price_min_raw']
    price_max_raw = res['price_max_raw']
    owned = res['owned']
    page = res['page']
    per_page = res['per_page']
    total_pages = res['total_pages']
    total_results = res['total_results']
    results = res['results']
    engine = res['engine']
    filters_qs = res['filters_qs']


    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT s.code, s.name,
               EXISTS (SELECT 1 FROM cards c JOIN user_collection uc ON uc.card_id = c.id
                       WHERE c.set_code = s.code) AS owned
        FROM sets s
        WHERE s.code IS NOT NULL
        ORDER BY s.name
    ''')
    all_sets = [
        {'code': code, 'name': name, 'owned': bool(owned_flag)}
        for code, name, owned_flag in cursor.fetchall()
    ]
    set_names = {s['code']: s['name'] for s in all_sets}
    if owned:
        all_sets = [s for s in all_sets if s['owned']]
    conn.close()

    # Selected sets render as tags above the filter input: names are shortened
    # to roughly 12 characters with "..", and when more tags are selected than
    # fit a trailing ".." tag signals the overflow.
    def _set_tag_label(name):
        return name if len(name) <= 12 else name[:12] + '..'

    selected_set_tags = [
        {'code': code, 'name': set_names.get(code, code),
         'label': _set_tag_label(set_names.get(code, code))}
        for code in sets
    ]
    selected_tags_shown = selected_set_tags[:4]
    selected_tags_overflow = len(selected_set_tags) > len(selected_tags_shown)

    # Selection scope: a stable key per query/filter combination (page excluded)
    # so a selection survives pagination but a new search starts fresh.
    selection_scope = 'search-' + hashlib.sha1(
        filters_qs().encode('utf-8')
    ).hexdigest()[:12]

    return render_template('search.html',
                           query=query, results=results, total_results=total_results,
                           selection_scope=selection_scope,
                           page=page, per_page=per_page, total_pages=total_pages,
                           engine=engine, all_sets=all_sets,
                           filters=filters_qs,
                           selected_sets=sets,
                           selected_set_tags=selected_tags_shown,
                           selected_tags_overflow=selected_tags_overflow,
                           selected_rarities=rarities,
                           selected_colors=colors, color_mode=color_mode,
                           card_name=card_name, card_text=card_text,
                           card_type=card_type, abilities=abilities,
                           cmc=cmc_raw,
                           price_min=price_min_raw, price_max=price_max_raw,
                           owned=owned)

@app.route('/fetch_sets', methods=['POST'])
def fetch_sets():
    """Fetch and store sets from Scryfall API"""
    try:
        sets_data = get_scryfall_sets()
    except ScryfallRateLimited as e:
        return jsonify({'success': False, 'message': str(e)})
    if sets_data and 'data' in sets_data:
        store_sets(sets_data['data'])
        return jsonify({'success': True, 'message': f'Fetched and stored {len(sets_data["data"])} sets'})
    else:
        return jsonify({'success': False, 'message': 'Failed to fetch sets'})

@app.route('/fetch_cards/<set_code>', methods=['POST'])
def fetch_cards(set_code):
    """Fetch and store cards for a specific set"""
    try:
        cards_data = get_cards_by_set(set_code)
    except ScryfallRateLimited as e:
        return jsonify({'success': False, 'message': str(e)})
    if cards_data:
        store_cards(cards_data, set_code)
        return jsonify({'success': True, 'message': f'Fetched and stored {len(cards_data)} cards for set {set_code}'})
    else:
        return jsonify({'success': False, 'message': f'Failed to fetch cards for set {set_code}'})

@app.route('/api/card_names')
def api_card_names():
    """Return up to 8 distinct card names starting with the query (for autocomplete)."""
    q = normalize_card_name((request.args.get('q') or '').strip())
    if len(q) < 2:
        return jsonify({'names': []})
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'SELECT DISTINCT name FROM cards WHERE name LIKE ? ORDER BY name LIMIT 8',
        (f'{q}%',),
    )
    names = [r[0] for r in cursor.fetchall()]
    conn.close()
    return jsonify({'names': names})


@app.route('/api/deck_add_search')
def deck_add_search_api():
    """Search cards for the deck-builder add panel.

    Returns up to 15 matches with name, mana cost, type, price and owned
    copies. scope is one of owned_first (default), owned_only or all.
    """
    q = normalize_card_name((request.args.get('q') or '').strip())
    scope = request.args.get('scope') or 'owned_first'
    if len(q) < 2:
        return jsonify({'results': []})

    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    like = f'%{q}%'
    cursor.execute('''
        SELECT c.name, c.mana_cost, c.prices, c.image_uris, c.type_line,
               COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity END), 0) AS nf,
               COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity END), 0) AS f
        FROM cards c
        LEFT JOIN user_collection uc ON uc.card_id = c.id
        WHERE c.name LIKE ? OR c.type_line LIKE ?
        GROUP BY c.id
        ORDER BY c.name COLLATE NOCASE
        LIMIT 60
    ''', (like, like))
    currency = get_currency()
    results = []
    for name, mana_cost, prices, image_uris, type_line, nf, f in cursor.fetchall():
        own = (nf or 0) + (f or 0)
        if scope == 'owned_only' and own == 0:
            continue
        img = parse_optional(image_uris) or {}
        results.append({
            'name': name,
            'mana_cost': mana_cost or '',
            'type_line': type_line or '',
            'own': own,
            'price': price_with_fallback(cursor, name, prices, False, currency),
            'image': img.get('small') or img.get('normal'),
        })
    conn.close()

    if scope == 'owned_first':
        results.sort(key=lambda r: (r['own'] == 0, r['name'].lower()))
    return jsonify({'results': results[:15]})


@app.route('/api/card_by_name')
def api_card_by_name():
    """Return card detail JSON for the most recent printing of a name.

    Used by the deck view to show card details inline. Prefers a printing that
    has an image; otherwise falls back to the most recently added record.
    """
    name = normalize_card_name((request.args.get('name') or '').strip())
    if not name:
        return jsonify({'success': False, 'message': 'Missing name'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, name, mana_cost, cmc, type_line, oracle_text, power, toughness,
               set_code, set_name, collector_number, rarity, artist,
               legalities, prices, image_uris, card_faces
        FROM cards
        WHERE name = ?
        ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC
        LIMIT 1
    ''', (name,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return jsonify({'success': False, 'message': f'Card "{name}" is not in the local database'}), 404

    def parse(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except (ValueError, TypeError):
            return None

    card = {
        'id': row[0], 'name': row[1], 'mana_cost': row[2], 'cmc': row[3],
        'type_line': row[4], 'oracle_text': row[5], 'power': row[6], 'toughness': row[7],
        'set_code': row[8], 'set_name': row[9], 'collector_number': row[10],
        'rarity': row[11], 'artist': row[12],
        'legalities': parse(row[13]),
        'prices': parse(row[14]),
        'image_uris': parse(row[15]),
        'card_faces': parse(row[16]),
    }
    return jsonify({'success': True, 'card': card})

@app.route('/add_set_to_collection/<set_code>', methods=['POST'])
def add_set_to_collection(set_code):
    """Add 1x of every card in a set to the collection pool.

    Auto-fetches cards from Scryfall if they aren't loaded locally yet.
    Idempotent: cards already present in the pool are left alone.
    """
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT name, foil_only FROM sets WHERE code = ?', (set_code,))
        set_row = cursor.fetchone()
        conn.close()
        if not set_row:
            return jsonify({'success': False, 'message': f'Set {set_code} not found. Refresh sets first.'})
        foil_only = bool(set_row[1])

        # Ensure cards are loaded locally; auto-fetch from Scryfall if not.
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM cards WHERE set_code = ?', (set_code,))
        card_count = cursor.fetchone()[0]
        conn.close()
        if card_count == 0:
            cards_data = get_cards_by_set(set_code)
            if not cards_data:
                return jsonify({'success': False, 'message': f'No cards available for set {set_code} from Scryfall'})
            store_cards(cards_data, set_code)

        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM cards WHERE set_code = ?', (set_code,))
        card_ids = [row[0] for row in cursor.fetchall()]
        conn.close()

        added = 0
        for card_id in card_ids:
            if ensure_in_collection(card_id, is_foil=foil_only, min_quantity=1):
                added += 1

        return jsonify({
            'success': True,
            'added': added,
            'already_present': len(card_ids) - added,
            'message': f'Added {added} new card(s) to My Collection; {len(card_ids) - added} already present.'
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error adding set to collection: {str(e)}'})

@app.route('/api/tile_gallery_images')
def api_tile_gallery_images():
    """List project-bundled images available to pick as a group or deck tile image."""
    folder = os.path.join(app.static_folder, GALLERY_DIR)
    images = []
    if os.path.isdir(folder):
        for fname in sorted(os.listdir(folder)):
            ext = fname.rsplit('.', 1)[-1].lower() if '.' in fname else ''
            if ext in ALLOWED_IMAGE_EXTENSIONS:
                images.append(url_for('static', filename=f'{GALLERY_DIR}/{fname}'))
    return jsonify({'images': images})

@app.route('/collection_groups', methods=['POST'])
def create_collection_group():
    """Create a custom (non-set) collection group."""
    name = (request.form.get('name') or '').strip()
    image_url = (request.form.get('image_url') or '').strip() or None
    if not name:
        return redirect(url_for('view_collection'))
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'INSERT INTO collection_groups (name, image_url) VALUES (?, ?)',
        (name, image_url)
    )
    group_id = cursor.lastrowid
    conn.commit()

    upload = request.files.get('image_file')
    if upload and upload.filename:
        saved_url = save_group_image(upload, group_id, name)
        if saved_url:
            cursor.execute('UPDATE collection_groups SET image_url = ? WHERE id = ?', (saved_url, group_id))
            conn.commit()
    conn.close()
    return redirect(url_for('view_collection_group', group_id=group_id))

def _selection_card_ids(data):
    """Deduplicated card ids from a selection action payload, in input order."""
    raw = data.get('card_ids') or []
    if not isinstance(raw, list):
        return []
    ids = []
    seen = set()
    for card_id in raw:
        if not card_id:
            continue
        card_id = str(card_id)
        if card_id not in seen:
            seen.add(card_id)
            ids.append(card_id)
    return ids


def _selection_cards(cursor, card_ids):
    """Resolve card ids to (id, name) rows, keeping the input order."""
    if not card_ids:
        return []
    placeholders = ','.join('?' for _ in card_ids)
    rows = cursor.execute(
        f'SELECT id, name FROM cards WHERE id IN ({placeholders})', card_ids
    ).fetchall()
    by_id = {row[0]: row[1] for row in rows}
    return [(card_id, by_id[card_id]) for card_id in card_ids if card_id in by_id]


def _selection_owned(cursor, card_ids):
    """Card ids from the input that exist in My Collection (either finish)."""
    if not card_ids:
        return set()
    placeholders = ','.join('?' for _ in card_ids)
    rows = cursor.execute(
        'SELECT card_id FROM user_collection '
        f'WHERE card_id IN ({placeholders}) GROUP BY card_id '
        'HAVING SUM(quantity) > 0', card_ids
    ).fetchall()
    return {row[0] for row in rows}


@app.route('/api/selection/options')
def selection_options():
    """Existing binders and decks for the reusable selection-mode pickers."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    default_id = get_default_group_id()
    binders = [
        {'id': row[0], 'name': row[1]}
        for row in cursor.execute('''
            SELECT id, name FROM collection_groups
            WHERE set_code IS NULL AND id != ?
            ORDER BY name COLLATE NOCASE
        ''', (default_id,))
    ]
    decks = [
        {'id': row[0], 'name': row[1]}
        for row in cursor.execute('SELECT id, name FROM decks ORDER BY name COLLATE NOCASE')
    ]
    conn.close()
    return jsonify({'success': True, 'binders': binders, 'decks': decks})


@app.route('/api/selection/collection/preview', methods=['POST'])
def selection_collection_preview():
    """Before/after My Collection quantities for the batch add confirmation."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({'success': False, 'message': 'No cards selected'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({'success': False, 'message': 'No valid cards selected'}), 400
    items = []
    for card_id, name in cards:
        before = cursor.execute(
            'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = 0',
            (card_id,),
        ).fetchone()
        before = before[0] if before else 0
        items.append({
            'card_id': card_id, 'name': name,
            'before': before, 'after': before + 1,
        })
    conn.close()
    return jsonify({'success': True, 'count': len(items), 'items': items})


@app.route('/api/selection/collection/add', methods=['POST'])
def selection_collection_add():
    """Add 1 non-foil copy of each selected card to My Collection (the pool)."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({'success': False, 'message': 'No cards selected'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({'success': False, 'message': 'No valid cards selected'}), 400
    for card_id, _name in cards:
        _add_to_collection_cursor(cursor, card_id, 1, is_foil=False, group_id=None)
    conn.commit()
    conn.close()
    return jsonify({
        'success': True, 'added': len(cards),
        'message': f'Added {len(cards)} card(s) to My Collection',
    })


@app.route('/api/selection/collection/delete', methods=['POST'])
def selection_collection_delete():
    """Completely remove selected owned cards from My Collection and binders."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({'success': False, 'message': 'No cards selected'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({'success': False, 'message': 'No valid cards selected'}), 400
    owned = _selection_owned(cursor, [card_id for card_id, _name in cards])
    if not owned:
        conn.close()
        return jsonify({
            'success': False,
            'message': 'Selected cards are not in My Collection',
        }), 400
    for card_id in owned:
        delete_card_completely(cursor, card_id)
    conn.commit()
    conn.close()
    return jsonify({
        'success': True, 'removed': len(owned),
        'message': f'Removed {len(owned)} card(s) from My Collection',
    })


@app.route('/api/selection/binder', methods=['POST'])
def selection_add_to_binder():
    """Add the selection to an existing binder or create a new binder with it."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({'success': False, 'message': 'No cards selected'}), 400
    new_name = (data.get('new_name') or '').strip()
    binder_id = data.get('binder_id')
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({'success': False, 'message': 'No valid cards selected'}), 400
    owned = _selection_owned(cursor, [card_id for card_id, _name in cards])
    members = [(card_id, name) for card_id, name in cards if card_id in owned]
    if not members:
        conn.close()
        return jsonify({
            'success': False,
            'message': 'Selected cards are not in My Collection yet',
        }), 400
    if new_name:
        cursor.execute('INSERT INTO collection_groups (name) VALUES (?)', (new_name,))
        binder_id = cursor.lastrowid
    else:
        try:
            binder_id = int(binder_id)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({'success': False, 'message': 'Choose a binder or enter a new name'}), 400
        if not _is_custom_binder(cursor, binder_id):
            conn.close()
            return jsonify({'success': False, 'message': 'Binder not found'}), 400
    for card_id, _name in members:
        add_binder_membership(cursor, binder_id, card_id)
    _touch_group(cursor, binder_id)
    conn.commit()
    conn.close()
    return jsonify({
        'success': True, 'binder_id': binder_id, 'added': len(members),
        'message': f'Added {len(members)} card(s) to binder',
    })


@app.route('/api/selection/deck', methods=['POST'])
def selection_add_to_deck():
    """Add the selection to an existing deck or create a new deck prefilled with it."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({'success': False, 'message': 'No cards selected'}), 400
    new_name = (data.get('new_name') or '').strip()
    deck_id = data.get('deck_id')
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    if new_name:
        cursor.execute(
            'INSERT INTO decks (name, description, format) VALUES (?, ?, ?)',
            (new_name, None, None),
        )
        deck_id = cursor.lastrowid
    else:
        try:
            deck_id = int(deck_id)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({'success': False, 'message': 'Choose a deck or enter a new name'}), 400
        if not cursor.execute('SELECT 1 FROM decks WHERE id = ?', (deck_id,)).fetchone():
            conn.close()
            return jsonify({'success': False, 'message': 'Deck not found'}), 400
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({'success': False, 'message': 'No valid cards selected'}), 400
    for _card_id, card_name in cards:
        row = cursor.execute(
            'SELECT quantity FROM deck_cards WHERE deck_id = ? AND card_name = ? '
            'AND is_sideboard = FALSE', (deck_id, card_name)
        ).fetchone()
        if row:
            cursor.execute(
                'UPDATE deck_cards SET quantity = ? WHERE deck_id = ? AND card_name = ? '
                'AND is_sideboard = FALSE', (row[0] + 1, deck_id, card_name)
            )
        else:
            cursor.execute(
                'INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) '
                'VALUES (?, ?, 1, FALSE)', (deck_id, card_name)
            )
    if not cursor.execute('SELECT image_url FROM decks WHERE id = ?', (deck_id,)).fetchone()[0]:
        for _card_id, card_name in cards:
            pick = cursor.execute(
                'SELECT image_uris FROM cards WHERE name = ? '
                'ORDER BY (image_uris IS NULL OR image_uris = ""), created_at DESC LIMIT 1',
                (card_name,),
            ).fetchone()
            img = None
            if pick:
                parsed = parse_optional(pick[0]) or {}
                img = parsed.get('art_crop') or parsed.get('normal')
            if img:
                cursor.execute('UPDATE decks SET image_url = ? WHERE id = ?', (img, deck_id))
                break
    cursor.execute('UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?', (deck_id,))
    conn.commit()
    conn.close()
    return jsonify({
        'success': True, 'deck_id': deck_id, 'added': len(cards),
        'message': f'Added {len(cards)} card(s) to deck',
    })


@app.route('/api/selection/export', methods=['POST'])
def selection_export():
    """Download the selection as an Arena-format text file (1 copy per card)."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({'success': False, 'message': 'No cards selected'}), 400
    set_code = re.sub(r'[^a-zA-Z0-9_-]+', '', str(data.get('set_code') or '')).lower()
    filename = f'{set_code}-selection.txt' if set_code else 'selection.txt'
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    conn.close()
    if not cards:
        return jsonify({'success': False, 'message': 'No valid cards selected'}), 400
    lines = ''.join(f'1 {name}\n' for _card_id, name in cards)
    return Response(
        lines, mimetype='text/plain',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@app.route('/collection_groups/<int:group_id>/cards/add', methods=['POST'])
def add_card_to_collection_group(group_id):
    """Hand-pick an owned pool card into a binder (membership only)."""
    data = request.get_json(silent=True) or request.form
    card_id = data.get('card_id')
    if not card_id:
        return jsonify({'success': False, 'message': 'Invalid card ID'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    if not _is_custom_binder(cursor, group_id):
        conn.close()
        return jsonify({'success': False, 'message': 'Not a custom binder'}), 400
    non_foil_qty, foil_qty = get_collection_totals(card_id)
    if non_foil_qty + foil_qty <= 0:
        conn.close()
        return jsonify({'success': False, 'message': 'Card is not in My Collection'}), 400
    add_binder_membership(cursor, group_id, card_id)
    _touch_group(cursor, group_id)
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Added to binder'})


@app.route('/collection_groups/<int:group_id>/cards/remove', methods=['POST'])
def remove_card_from_collection_group(group_id):
    """Remove a card from a binder. Membership only; pool ownership is kept."""
    data = request.get_json(silent=True) or request.form
    card_id = data.get('card_id')
    if not card_id:
        return jsonify({'success': False, 'message': 'Invalid card ID'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    if not _is_custom_binder(cursor, group_id):
        conn.close()
        return jsonify({'success': False, 'message': 'Not a custom binder'}), 400
    remove_binder_membership(cursor, group_id, card_id)
    _touch_group(cursor, group_id)
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Removed from binder'})


@app.route('/collection_groups/<int:group_id>/update', methods=['POST'])
def update_collection_group(group_id):
    """Rename a group or override its image."""
    name = (request.form.get('name') or '').strip()
    image_url = (request.form.get('image_url') or '').strip() or None
    if not name:
        return redirect(url_for('view_collection_group', group_id=group_id))

    upload = request.files.get('image_file')
    if upload and upload.filename:
        saved_url = save_group_image(upload, group_id, name)
        if saved_url:
            image_url = saved_url

    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'UPDATE collection_groups SET name = ?, image_url = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (name, image_url, group_id)
    )
    conn.commit()
    conn.close()
    return redirect(url_for('view_collection_group', group_id=group_id))

@app.route('/collection_groups/<int:group_id>/delete', methods=['POST'])
def delete_collection_group(group_id):
    """Delete a binder and its membership. Pool ownership is never changed."""
    default_id = get_default_group_id()
    if group_id == default_id:
        return jsonify({'success': False, 'message': 'The default "My Collection" group cannot be deleted.'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM binder_cards WHERE group_id = ?', (group_id,))
    cursor.execute('DELETE FROM collection_groups WHERE id = ?', (group_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Group deleted'})

@app.route('/settings')
def view_settings():
    """Settings page: appearance, currency and data management."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    try:
        stats = {
            'total_cards': cursor.execute('SELECT COUNT(*) FROM cards').fetchone()[0],
            'total_sets': cursor.execute('SELECT COUNT(*) FROM sets').fetchone()[0],
            'collection_cards': cursor.execute(
                'SELECT COALESCE(SUM(quantity), 0) FROM user_collection').fetchone()[0],
            'total_decks': cursor.execute('SELECT COUNT(*) FROM decks').fetchone()[0],
        }
    finally:
        conn.close()
    return render_template('settings.html', stats=stats,
                           current_theme=get_theme(),
                           current_currency=get_currency())

@app.route('/theme-demo')
def view_theme_demo():
    """Theme demo page showing Kaldheim theme"""
    return render_template('theme_demo.html')

@app.route('/get_database_stats')
def get_database_stats():
    """Get database statistics"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Get total cards count
        cursor.execute('SELECT COUNT(*) FROM cards')
        total_cards = cursor.fetchone()[0]
        
        # Get total sets count
        cursor.execute('SELECT COUNT(*) FROM sets')
        total_sets = cursor.fetchone()[0]
        
        # Get cards in collection count (copies across the pool)
        cursor.execute('SELECT COALESCE(SUM(quantity), 0) FROM user_collection')
        collection_cards = cursor.fetchone()[0]
        
        # Get total decks count
        cursor.execute('SELECT COUNT(*) FROM decks')
        total_decks = cursor.fetchone()[0]
        
        conn.close()
        
        return jsonify({
            'success': True,
            'stats': {
                'total_cards': total_cards,
                'total_sets': total_sets,
                'collection_cards': collection_cards,
                'total_decks': total_decks
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error getting database stats: {str(e)}'
        })

def get_deck_value(cursor, deck_id, currency='USD'):
    """Sum of best-printing price x quantity for every card in a deck (main + sideboard)."""
    cursor.execute(
        'SELECT card_name, SUM(quantity) FROM deck_cards WHERE deck_id = ? GROUP BY card_name',
        (deck_id,)
    )
    card_totals = cursor.fetchall()
    prices_by_name = get_best_prices_for_card_names(cursor, [name for name, _ in card_totals], currency)

    total = 0.0
    for card_name, quantity in card_totals:
        price = prices_by_name.get(card_name)
        if price:
            total += price * quantity
    return total


def get_best_prices_for_card_names(cursor, card_names, currency='USD'):
    """Batch-resolve the non-foil price (in the given currency) for the best card of each name.

    Names are normalized before lookup, so legacy "A-" deck names resolve to
    the normalized card/twin. A card whose own prices are null falls back to
    its twin's price. A single query pulls the candidates per chunk, ordered by
    preferred card (one with image_uris, then most recently added).
    """
    unique_names = list(dict.fromkeys(
        normalize_card_name(name) for name in card_names if name
    ))
    if not unique_names:
        return {}

    prices_by_normalized = {}
    CHUNK_SIZE = 500  # stay well under SQLite's default bound-parameter limit
    for i in range(0, len(unique_names), CHUNK_SIZE):
        chunk = unique_names[i:i + CHUNK_SIZE]
        placeholders = ','.join('?' for _ in chunk)
        cursor.execute(f'''
            SELECT name, prices, (image_uris IS NULL OR image_uris = '') AS no_image, created_at
            FROM cards
            WHERE name IN ({placeholders})
            ORDER BY name, no_image, created_at DESC
        ''', chunk)

        for name, prices, _no_image, _created_at in cursor.fetchall():
            key = normalize_card_name(name)
            if key in prices_by_normalized:
                continue  # already have the best card for this name (first row per name)
            price = price_with_fallback(cursor, key, prices, False, currency)
            if price:
                prices_by_normalized[key] = price
    return {
        name: prices_by_normalized[normalize_card_name(name)]
        for name in card_names
        if normalize_card_name(name) in prices_by_normalized
    }

@app.route('/decks')
def decks():
    """Display all decks with ownership stats."""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Get all decks
        cursor.execute('''
            SELECT id, name, description, format, image_url, created_at, updated_at
            FROM decks
            ORDER BY updated_at DESC
        ''')
        decks = cursor.fetchall()

        # Get every deck's cards in one query instead of two round-trips per deck
        cursor.execute('''
            SELECT deck_id, card_name, quantity, is_sideboard
            FROM deck_cards
            ORDER BY deck_id, card_name
        ''')
        main_by_deck = {}
        sideboard_by_deck = {}
        all_card_names = []
        for deck_id, card_name, quantity, is_sideboard in cursor.fetchall():
            card_name = normalize_card_name(card_name)
            bucket = sideboard_by_deck if is_sideboard else main_by_deck
            bucket.setdefault(deck_id, []).append((card_name, quantity))
            all_card_names.append(card_name)

        # Resolve every card's price once instead of once per deck per card
        prices_by_name = get_best_prices_for_card_names(cursor, all_card_names, get_currency())

        # Copies owned per card name across the whole collection (any card, both finishes)
        cursor.execute('''
            SELECT c.name, COALESCE(SUM(uc.quantity), 0)
            FROM user_collection uc JOIN cards c ON c.id = uc.card_id
            GROUP BY c.name
        ''')
        owned_by_name = dict(cursor.fetchall())

        # Distinct colors per deck (for the color pips next to each deck name),
        # resolved by normalized name so legacy "A-" deck rows still pick up colors.
        colors_by_deck = {}
        normalized_names = list(dict.fromkeys(all_card_names))
        if normalized_names:
            color_by_name = {}
            for i in range(0, len(normalized_names), 500):
                chunk = normalized_names[i:i + 500]
                ph = ','.join('?' for _ in chunk)
                for name, ci in cursor.execute(
                        f'SELECT name, color_identity FROM cards WHERE name IN ({ph})', chunk):
                    color_by_name.setdefault(name, ci)
            for deck_id, rows in list(main_by_deck.items()) + list(sideboard_by_deck.items()):
                for card_name, _quantity in rows:
                    for letter in (parse_optional(color_by_name.get(card_name)) or []):
                        if letter in COLOR_ORDER:
                            colors_by_deck.setdefault(deck_id, set()).add(letter)

        deck_data = []
        for deck in decks:
            deck_id, name, description, format_name, image_url, created_at, updated_at = deck

            main_deck = main_by_deck.get(deck_id, [])
            sideboard = sideboard_by_deck.get(deck_id, [])

            totals = {}
            for card_name, quantity in main_deck + sideboard:
                totals[card_name] = totals.get(card_name, 0) + quantity
            value = sum(
                prices_by_name[card_name] * quantity
                for card_name, quantity in totals.items()
                if card_name in prices_by_name
            )

            required = sum(totals.values())
            owned_copies = sum(
                min(owned_by_name.get(card_name, 0), quantity)
                for card_name, quantity in totals.items()
            )
            main_total = sum(q for _, q in main_deck)
            side_total = sum(q for _, q in sideboard)
            missing = [n for n in totals if n not in owned_by_name]

            deck_data.append({
                'id': deck_id,
                'name': name,
                'description': description,
                'format': format_name,
                'image_url': image_url,
                'created_at': created_at,
                'updated_at': updated_at,
                'main_deck': main_deck,
                'sideboard': sideboard,
                'value': value,
                'main_total': main_total,
                'side_total': side_total,
                'total_cards': required,
                'owned_copies': owned_copies,
                'missing': missing,
                'pct': (owned_copies / required * 100) if required else 0,
                'colors': ''.join(sorted(colors_by_deck.get(deck_id, ()), key=COLOR_ORDER.index)),
            })

        conn.close()
        
        return render_template('decks.html', decks=deck_data)
        
    except Exception as e:
        return f"Error loading decks: {str(e)}", 500

@app.route('/add_deck', methods=['POST'])
def add_deck():
    """Add a new deck"""
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        format_name = data.get('format', '').strip()
        main_deck = data.get('main_deck', [])
        sideboard = data.get('sideboard', [])
        
        if not name:
            return jsonify({'success': False, 'message': 'Deck name is required'})
        
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Insert deck
        cursor.execute('''
            INSERT INTO decks (name, description, format)
            VALUES (?, ?, ?)
        ''', (name, description, format_name))
        
        deck_id = cursor.lastrowid
        
        # Insert main deck cards
        for card in main_deck:
            card_name = normalize_card_name(card.get('name', '').strip())
            quantity = int(card.get('quantity', 1))
            if card_name:
                cursor.execute('''
                    INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                    VALUES (?, ?, ?, FALSE)
                ''', (deck_id, card_name, quantity))
        
        # Insert sideboard cards
        for card in sideboard:
            card_name = normalize_card_name(card.get('name', '').strip())
            quantity = int(card.get('quantity', 1))
            if card_name:
                cursor.execute('''
                    INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                    VALUES (?, ?, ?, TRUE)
                ''', (deck_id, card_name, quantity))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Deck added successfully'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error adding deck: {str(e)}'})

@app.route('/delete_deck', methods=['POST'])
def delete_deck():
    """Delete a deck"""
    try:
        data = request.get_json()
        deck_id = data.get('deck_id')
        
        if not deck_id:
            return jsonify({'success': False, 'message': 'Deck ID is required'})
        
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Delete deck (cascade will delete deck_cards)
        cursor.execute('DELETE FROM decks WHERE id = ?', (deck_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Deck deleted successfully'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error deleting deck: {str(e)}'})

@app.route('/deck/<int:deck_id>/clear', methods=['POST'])
def clear_deck(deck_id):
    """Remove every card from a deck without deleting the deck itself."""
    try:
        conn = sqlite3.connect(DATABASE)
        cur = conn.cursor()
        cur.execute('SELECT id FROM decks WHERE id = ?', (deck_id,))
        if not cur.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': 'Deck not found'}), 404
        cur.execute('DELETE FROM deck_cards WHERE deck_id = ?', (deck_id,))
        cur.execute('UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?', (deck_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Deck emptied'})
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error emptying deck: {str(e)}'})

@app.route('/delete_all_decks', methods=['POST'])
def delete_all_decks():
    """Delete all decks"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Get count before deleting
        cursor.execute('SELECT COUNT(*) FROM decks')
        count_before = cursor.fetchone()[0]
        
        # Delete all decks (cascade will delete deck_cards)
        cursor.execute('DELETE FROM decks')
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': f'Successfully deleted {count_before} decks from the database'
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error deleting decks: {str(e)}'})

def store_single_card(card_data):
    """Store a single card in the database"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Extract basic card information
    card_name = normalize_card_name(card_data.get('name', ''))
    card_oracle_text = card_data.get('oracle_text', '')
    mana_cost = card_data.get('mana_cost', '')
    type_line = card_data.get('type_line', '')

    # Handle card_faces data - store as JSON for better parsing
    card_faces_data = card_data.get('card_faces', [])
    if card_faces_data:
        card_faces_data = normalize_card_faces(card_faces_data)
        card_name = card_faces_data[0].get('name', '') + " // " + card_faces_data[1].get('name', '') 
        card_oracle_text = card_faces_data[0].get('oracle_text', '') + " \n//\n " + card_faces_data[1].get('oracle_text', '') 
        mana_cost = card_faces_data[0].get('mana_cost', '') + "  // " + card_faces_data[1].get('mana_cost', '') 
        type_line = card_faces_data[0].get('type_line', '') + " // " + card_faces_data[1].get('type_line', '') 

        # Store card_faces as JSON for better parsing
        card_faces = json.dumps(card_faces_data)
    else:
        # No card_faces data, store as empty string
        card_faces = ''
    
    # Convert other data to JSON strings
    legalities = json.dumps(card_data.get('legalities', {}))
    prices = json.dumps(card_data.get('prices', {}))
    prices_updated_at = utc_now_iso()
    prices_kept = False
    existing = cursor.execute(
        'SELECT prices, prices_updated_at FROM cards WHERE id = ?',
        (card_data.get('id'),)).fetchone()
    if existing and is_price_fresh(existing[1]):
        # 24 h rule: other data refreshes, but the stored prices stay as they are.
        prices, prices_updated_at, prices_kept = existing[0], existing[1], True
    related_uris = json.dumps(card_data.get('related_uris', {}))
    purchase_uris = json.dumps(card_data.get('purchase_uris', {}))
    image_uris = json.dumps(card_data.get('image_uris', {}))
    
    cursor.execute('''
        INSERT OR REPLACE INTO cards (
            id, name, mana_cost, cmc, type_line, oracle_text, power, toughness,
            colors, color_identity, legalities, games, reserved, foil, nonfoil,
            finishes, oversized, promo, reprint, variation, set_id, set_code,
            set_name, collector_number, rarity, artist, border_color, frame,
            full_art, textless, booster, story_spotlight, edhrec_rank, penny_rank,
            prices, related_uris, purchase_uris, image_uris, card_faces,
                prices_updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        card_data.get('id'),
        card_name,
        mana_cost,
        card_data.get('cmc', 0),
        type_line,
        card_oracle_text,
        card_data.get('power'),
        card_data.get('toughness'),
        json.dumps(card_data.get('colors', [])),
        json.dumps(card_data.get('color_identity', [])),
        legalities,
        json.dumps(card_data.get('games', [])),
        card_data.get('reserved', False),
        card_data.get('foil', False),
        card_data.get('nonfoil', False),
        json.dumps(card_data.get('finishes', [])),
        card_data.get('oversized', False),
        card_data.get('promo', False),
        card_data.get('reprint', False),
        card_data.get('variation', False),
        card_data.get('set_id'),
        card_data.get('set'),
        card_data.get('set_name'),
        card_data.get('collector_number'),
        card_data.get('rarity'),
        card_data.get('artist'),
        card_data.get('border_color'),
        card_data.get('frame'),
        card_data.get('full_art', False),
        card_data.get('textless', False),
        card_data.get('booster', False),
        card_data.get('story_spotlight', False),
        card_data.get('edhrec_rank'),
        card_data.get('penny_rank'),
        prices,
        related_uris,
        purchase_uris,
        image_uris,
        card_faces,
        prices_updated_at
    ))
    
    # Save legalities, keywords and prices history
    card_id = card_data.get('id')
    if card_id:
        save_legalities_history(cursor, card_id, card_data.get('legalities', {}))
        save_card_keywords(cursor, card_id, card_data.get('keywords', []))
        if not prices_kept:
            save_prices_history(cursor, card_id, card_data.get('prices', {}))
    
    conn.commit()
    conn.close()

@app.route('/refresh_card/<card_id>')
def refresh_card(card_id):
    """Refresh card data from Scryfall API"""
    try:
        # Get the card from Scryfall API
        card_data = get_card_from_scryfall(card_id)
        if not card_data:
            return "Card not found in Scryfall API", 404
        
        # Store the updated card data
        store_single_card(card_data)
        
        return f"Card {card_id} refreshed successfully. <a href='/card/{card_id}'>View card</a>"
        
    except ScryfallRateLimited as e:
        return str(e), 429
    except Exception as e:
        return f"Error refreshing card: {str(e)}", 500

DECK_FORMAT_ORDER = [
    'standard', 'pioneer', 'modern', 'legacy', 'vintage', 'commander',
    'pauper', 'brawl', 'historic', 'timeless', 'alchemy', 'explorer',
    'gladiator', 'oathbreaker', 'premodern', 'predh', 'penny', 'duel',
    'oldschool', 'future', 'draft', 'sealed', 'standardbrawl',
    'paupercommander',
]

_FORMATS_MIN_60 = {
    'standard', 'pioneer', 'modern', 'legacy', 'vintage', 'pauper',
    'historic', 'timeless', 'alchemy', 'explorer', 'gladiator',
    'premodern', 'penny', 'duel', 'oldschool', 'future',
}
_FORMATS_MIN_40 = {'draft', 'sealed'}
_FORMATS_EXACT = {
    'commander': 100,
    'predh': 100,
    'paupercommander': 100,
    'brawl': 60,
    'standardbrawl': 60,
    'oathbreaker': 60,
}


def get_stored_deck_formats(cursor):
    """Distinct format keys present in stored card legality data, ordered."""
    formats = set()
    for (key,) in cursor.execute(
            'SELECT DISTINCT j.key FROM cards, json_each(cards.legalities) AS j '
            "WHERE cards.legalities IS NOT NULL AND json_valid(cards.legalities)"):
        if key:
            formats.add(str(key).lower())
    for (format_name,) in cursor.execute(
            'SELECT DISTINCT format_name FROM card_legalities_history '
            "WHERE format_name IS NOT NULL AND format_name != ''"):
        formats.add(str(format_name).lower())
    ordered = [f for f in DECK_FORMAT_ORDER if f in formats]
    ordered.extend(sorted(f for f in formats if f not in DECK_FORMAT_ORDER))
    return ordered


def format_display_name(fmt):
    return fmt.replace('_', ' ').title()


def _format_expectation(fmt):
    if fmt in _FORMATS_EXACT:
        return 'exact', _FORMATS_EXACT[fmt]
    if fmt in _FORMATS_MIN_60:
        return 'min', 60
    if fmt in _FORMATS_MIN_40:
        return 'min', 40
    return None


def _is_legendary_creature(type_line):
    lowered = (type_line or '').lower()
    return 'legendary' in lowered and 'creature' in lowered


def compute_deck_warnings(cursor, format_name, main_cards, side_cards):
    """Non-blocking playability warnings for a deck in its selected format.

    `main_cards`/`side_cards` are rows from get_deck_card_rows (normalized
    card names). The Commander identity check treats the first legendary
    creature in the main deck as the commander.
    """
    fmt = (format_name or '').strip().lower()
    if not fmt:
        return []
    label = format_display_name(fmt)
    warnings = []

    names = sorted({r['name'] for r in list(main_cards) + list(side_cards)})
    card_info = {}
    if names:
        placeholders = ','.join('?' for _ in names)
        for name, legalities, color_identity, type_line in cursor.execute(
                f'SELECT name, legalities, color_identity, type_line '
                f'FROM cards WHERE name IN ({placeholders}) ORDER BY name, id', names):
            info = card_info.setdefault(name, {
                'legalities': {},
                'color_identity': parse_optional(color_identity) or [],
                'type_line': type_line or '',
            })
            parsed_legalities = parse_optional(legalities) or {}
            if isinstance(parsed_legalities, dict):
                info['legalities'].update(parsed_legalities)

    banned = []
    for name in names:
        info = card_info.get(name)
        if not info:
            continue
        status = str(info['legalities'].get(fmt, '')).lower()
        if status == 'banned':
            banned.append(name)
    if banned:
        warnings.append(f'Banned in {label}: ' + ', '.join(banned))

    main_total = sum(r['quantity'] for r in main_cards)
    expectation = _format_expectation(fmt)
    if expectation:
        kind, count = expectation
        if kind == 'exact' and main_total != count:
            warnings.append(
                f'{label} decks need exactly {count} cards (this deck has {main_total}).')
        elif kind == 'min' and main_total < count:
            warnings.append(
                f'{label} decks need at least {count} cards (this deck has {main_total}).')

    if fmt == 'commander':
        commander = next(
            (r['name'] for r in main_cards
             if _is_legendary_creature(card_info.get(r['name'], {}).get('type_line'))),
            None,
        )
        if commander:
            cmd_identity = set(card_info.get(commander, {}).get('color_identity', []))
            outside = []
            seen = set()
            for r in main_cards:
                name = r['name']
                if name in seen:
                    continue
                seen.add(name)
                identity = set(card_info.get(name, {}).get('color_identity', []))
                if not identity.issubset(cmd_identity):
                    outside.append(name)
            if outside:
                identity_label = ''.join(sorted(cmd_identity)) or 'colorless'
                warnings.append(
                    f"Outside the commander's color identity ({identity_label}): "
                    + ', '.join(outside))

    return warnings


@app.route('/api/deck/<int:deck_id>/warnings')
def deck_warnings_api(deck_id):
    """Preview playability warnings for a format without saving the deck."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    row = cursor.execute('SELECT format FROM decks WHERE id = ?', (deck_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({'warnings': [], 'error': 'Deck not found'}), 404
    format_name = request.args.get('format')
    if format_name is None:
        format_name = row[0]
    rows = get_deck_card_rows(cursor, deck_id, get_currency())
    main_cards = [r for r in rows if not r['is_sideboard']]
    side_cards = [r for r in rows if r['is_sideboard']]
    warnings = compute_deck_warnings(cursor, format_name, main_cards, side_cards)
    conn.close()
    return jsonify({'warnings': warnings, 'format': format_name})


@app.route('/deck/<int:deck_id>')
def deck_view(deck_id):
    """Deck builder: deck header + inline main/sideboard card tables."""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT id, name, description, format, image_url, created_at, updated_at
            FROM decks
            WHERE id = ?
        ''', (deck_id,))
        deck = cursor.fetchone()

        if not deck:
            conn.close()
            return "Deck not found", 404

        deck_id, name, description, format_name, image_url, created_at, updated_at = deck
        currency = get_currency()
        deck_value = get_deck_value(cursor, deck_id, currency)
        rows = get_deck_card_rows(cursor, deck_id, currency)

        highlight_missing = [c for c in request.args.get('missing', '').split('|') if c]
        main_cards = [r for r in rows if not r['is_sideboard']]
        side_cards = [r for r in rows if r['is_sideboard']]
        main_total = sum(r['quantity'] for r in main_cards)
        side_total = sum(r['quantity'] for r in side_cards)
        required = main_total + side_total
        owned_copies = sum(min(r['in_collection'], r['quantity']) for r in rows if not r['missing'])
        missing_names = sorted({r['name'] for r in rows if r['missing']})
        unique_cards = len({r['name'] for r in rows})

        colors = deck_color_letters(cursor, deck_id)
        group_mode = request.args.get('group', 'type')
        if group_mode not in DECK_GROUP_MODES:
            group_mode = 'type'
        main_groups = group_deck_rows(main_cards, group_mode)
        side_groups = group_deck_rows(side_cards, group_mode)
        curve = deck_curve(rows)
        preview = next((r['image'] for r in sorted(rows, key=lambda r: -r['quantity']) if r['image']),
                       image_url)
        checks = [
            f'{required} cards · {unique_cards} unique',
            f"Colors: {' · '.join(colors)}" if colors else 'Colorless deck',
            (f'{len(missing_names)} missing from your collection' if missing_names else 'All cards owned'),
        ]
        stored_formats = get_stored_deck_formats(cursor)
        format_options = [(f, format_display_name(f)) for f in stored_formats]
        if format_name and not any(format_name.lower() == f.lower() for f in stored_formats):
            format_options.append((format_name, format_name))
        warnings = compute_deck_warnings(cursor, format_name, main_cards, side_cards)

        deck_data = {
            'id': deck_id,
            'name': name,
            'description': description,
            'format': format_name,
            'image_url': image_url,
            'created_at': created_at,
            'updated_at': updated_at,
            'main_cards': main_cards,
            'side_cards': side_cards,
            'main_total': main_total,
            'side_total': side_total,
            'total_cards': required,
            'unique_cards': unique_cards,
            'owned_copies': owned_copies,
            'missing_names': missing_names,
            'value': deck_value,
            'colors': colors,
            'main_groups': main_groups,
            'side_groups': side_groups,
            'group_mode': group_mode,
            'group_label': DECK_GROUP_LABELS[group_mode],
            'group_options': [(m, DECK_GROUP_LABELS[m]) for m in DECK_GROUP_MODES],
            'curve': curve,
            'preview': preview,
            'checks': checks,
            'warnings': warnings,
            'format_options': format_options,
            'pct': (owned_copies / required * 100) if required else 0,
        }
        all_sets = [
            {'code': code, 'name': sname, 'owned': bool(owned_flag)}
            for code, sname, owned_flag in cursor.execute(
                'SELECT s.code, s.name, '
                'EXISTS (SELECT 1 FROM cards c JOIN user_collection uc ON uc.card_id = c.id '
                'WHERE c.set_code = s.code) AS owned '
                'FROM sets s WHERE s.code IS NOT NULL ORDER BY s.name'
            ).fetchall()
        ]
        conn.close()
        return render_template('deck_view.html', deck=deck_data,
                               missing_cards=highlight_missing, currency=currency,
                               all_sets=all_sets)

    except Exception as e:
        return f"Error loading deck: {str(e)}", 500

@app.route('/deck/<int:deck_id>/cards', methods=['POST'])
def deck_cards_route(deck_id):
    """Add/update/remove a card row in a deck (main deck or sideboard), by name.

    quantity <= 0 removes the row; otherwise the (name, sideboard) row quantity is set.
    Set move=true to relocate a card to the other zone: the destination row is
    created/updated and the source row is deleted in the same transaction.
    Missing card names are synced from Scryfall before being accepted.
    """
    try:
        data = request.get_json() or {}
        name = normalize_card_name((data.get('name') or '').strip())
        quantity = int(data.get('quantity', 1))
        is_sideboard = bool(data.get('is_sideboard', False))
        moving = bool(data.get('move', False))
        if not name:
            return jsonify({'success': False, 'message': 'Card name is required'})

        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT name FROM decks WHERE id = ?', (deck_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': 'Deck not found'}), 404

        cursor.execute('SELECT COUNT(*) FROM cards WHERE name = ?', (name,))
        if cursor.fetchone()[0] == 0:
            still_missing = sync_missing_cards_from_scryfall([name])
            if still_missing:
                conn.close()
                return jsonify({'success': False, 'message': f'"{name}" not found on Scryfall'})
            cursor.execute('SELECT COUNT(*) FROM cards WHERE name = ?', (name,))

        if quantity <= 0:
            cursor.execute(
                'DELETE FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = ?',
                (deck_id, name, is_sideboard))
        else:
            cursor.execute(
                'UPDATE deck_cards SET quantity = ? WHERE deck_id = ? AND card_name = ? AND is_sideboard = ?',
                (quantity, deck_id, name, is_sideboard))
            if cursor.rowcount == 0:
                cursor.execute(
                    'INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) VALUES (?, ?, ?, ?)',
                    (deck_id, name, quantity, is_sideboard))
            if moving:
                # A move must not leave a copy behind in the zone it came from.
                cursor.execute(
                    'DELETE FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = ?',
                    (deck_id, name, not is_sideboard))

        # Use the first added card's art as the deck cover until the user changes it.
        cursor.execute('SELECT image_url FROM decks WHERE id = ?', (deck_id,))
        if not cursor.fetchone()[0]:
            cursor.execute('''
                SELECT image_uris FROM cards
                WHERE name = ?
                ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC LIMIT 1
            ''', (name,))
            pick = cursor.fetchone()
            img = None
            if pick:
                parsed = parse_optional(pick[0]) or {}
                img = parsed.get('art_crop') or parsed.get('normal')
            cursor.execute(
                'UPDATE decks SET image_url = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
                (img, deck_id))
        else:
            cursor.execute('UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?', (deck_id,))
        conn.commit()

        currency = get_currency()
        value = get_deck_value(cursor, deck_id, currency)
        cursor.execute(
            'SELECT COALESCE(SUM(quantity), 0) FROM deck_cards WHERE deck_id = ? AND is_sideboard = FALSE',
            (deck_id,))
        main_total = cursor.fetchone()[0]
        cursor.execute(
            'SELECT COALESCE(SUM(quantity), 0) FROM deck_cards WHERE deck_id = ? AND is_sideboard = TRUE',
            (deck_id,))
        side_total = cursor.fetchone()[0]
        conn.close()
        return jsonify({'success': True, 'main_total': main_total, 'side_total': side_total,
                        'value': value, 'message': 'Saved'})
    except ScryfallRateLimited as e:
        return rate_limited_response(e)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error: {str(e)}'})

@app.route('/deck/<int:deck_id>/add_to_collection', methods=['POST'])
def add_deck_to_collection(deck_id):
    """Ensure the pool holds the deck's cards (main + sideboard) in a deck binder.

    Reuses the custom "Deck: <name>" binder on repeat calls; ownership is
    ensured without double counting (a card already owned at or above the
    deck's quantity is left alone). Cards not found locally are synced from
    Scryfall the same way /update_deck does; whatever still can't be found is
    left out.
    """
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT name FROM decks WHERE id = ?', (deck_id,))
        deck_row = cursor.fetchone()
        if not deck_row:
            conn.close()
            return jsonify({'success': False, 'message': 'Deck not found'}), 404
        deck_name = deck_row[0]

        cursor.execute(
            'SELECT card_name, SUM(quantity) FROM deck_cards WHERE deck_id = ? GROUP BY card_name',
            (deck_id,)
        )
        card_totals = cursor.fetchall()
        conn.close()

        if not card_totals:
            return jsonify({'success': False, 'message': 'This deck has no cards to add'})

        # Legacy "A-" deck names resolve by normalized name; merge duplicates.
        merged = {}
        for raw_name, quantity in card_totals:
            key = normalize_card_name(raw_name)
            merged[key] = merged.get(key, 0) + quantity
        card_totals = list(merged.items())

        missing_set = set(validate_cards_in_database([name for name, _ in card_totals]))
        if missing_set:
            missing_set = set(sync_missing_cards_from_scryfall(list(missing_set)))

        group_name = f'Deck: {deck_name}'
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM collection_groups WHERE set_code IS NULL AND name = ?', (group_name,))
        row = cursor.fetchone()
        if row:
            group_id = row[0]
        else:
            cursor.execute('INSERT INTO collection_groups (name) VALUES (?)', (group_name,))
            group_id = cursor.lastrowid

        added = 0
        for card_name, quantity in card_totals:
            if card_name in missing_set:
                continue
            cursor.execute('''
                SELECT id FROM cards WHERE name = ?
                ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC
                LIMIT 1
            ''', (card_name,))
            card_row = cursor.fetchone()
            if not card_row:
                missing_set.add(card_name)
                continue
            card_id = card_row[0]
            # Ownership goes to the pool (ensure at least the deck's count);
            # the "Deck:" binder records membership only.
            _ensure_minimum_in_collection(
                cursor, card_id, min_quantity=quantity, is_foil=False, group_id=group_id
            )
            added += 1

        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'group_id': group_id,
            'group_name': group_name,
            'added': added,
            'missing_cards': sorted(missing_set),
            'message': f'Added {added} card(s) to "{group_name}"'
        })
    except ScryfallRateLimited as e:
        return rate_limited_response(e)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error adding deck to collection: {str(e)}'})

@app.route('/deck/new')
def deck_new():
    """Open an unsaved template deck in the builder (not stored until saved)."""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    stored_formats = get_stored_deck_formats(cursor)
    format_options = [(f, format_display_name(f)) for f in stored_formats]
    all_sets = [
        {'code': code, 'name': sname, 'owned': bool(owned_flag)}
        for code, sname, owned_flag in cursor.execute(
            'SELECT s.code, s.name, '
            'EXISTS (SELECT 1 FROM cards c JOIN user_collection uc ON uc.card_id = c.id '
            'WHERE c.set_code = s.code) AS owned '
            'FROM sets s WHERE s.code IS NOT NULL ORDER BY s.name'
        ).fetchall()
    ]
    conn.close()
    deck_data = {
        'id': None,
        'name': 'Untitled deck',
        'description': None,
        'format': '',
        'image_url': None,
        'created_at': None,
        'updated_at': None,
        'main_cards': [],
        'side_cards': [],
        'main_total': 0,
        'side_total': 0,
        'total_cards': 0,
        'unique_cards': 0,
        'owned_copies': 0,
        'missing_names': [],
        'value': 0,
        'colors': [],
        'main_groups': [],
        'side_groups': [],
        'group_mode': 'type',
        'group_label': DECK_GROUP_LABELS['type'],
        'group_options': [(m, DECK_GROUP_LABELS[m]) for m in DECK_GROUP_MODES],
        'curve': [],
        'preview': None,
        'checks': ['0 cards · 0 unique', 'Colorless deck', 'All cards owned'],
        'warnings': [],
        'format_options': format_options,
        'pct': 0,
        'is_new': True,
    }
    return render_template('deck_view.html', deck=deck_data,
                           missing_cards=[], currency=get_currency(),
                           all_sets=all_sets)


@app.route('/api/deck/save_draft', methods=['POST'])
def save_deck_draft():
    """Persist the unsaved template deck and its card list."""
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip() or 'Untitled deck'
    description = (data.get('description') or '').strip()
    format_name = (data.get('format') or '').strip()
    image_url = (data.get('image_url') or '').strip() or None
    cards = data.get('cards') or []

    merged = {}
    for entry in cards:
        card_name = normalize_card_name((entry.get('name') or '').strip())
        if not card_name:
            continue
        quantity = int(entry.get('quantity') or 0)
        if quantity <= 0:
            continue
        key = (card_name, bool(entry.get('is_sideboard')))
        merged[key] = merged.get(key, 0) + quantity

    names = sorted({key[0] for key in merged})
    missing = validate_cards_in_database(names)
    if missing:
        still_missing = sync_missing_cards_from_scryfall(missing)
        missing_set = set(still_missing)
        merged = {k: q for k, q in merged.items() if k[0] not in missing_set}
        names = sorted({key[0] for key in merged})
    else:
        still_missing = []

    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        'INSERT INTO decks (name, description, format, image_url) VALUES (?, ?, ?, ?)',
        (name, description, format_name, image_url),
    )
    deck_id = cursor.lastrowid
    for (card_name, is_sideboard), quantity in merged.items():
        cursor.execute(
            'INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) '
            'VALUES (?, ?, ?, ?)',
            (deck_id, card_name, quantity, int(is_sideboard)),
        )
    # Use the first card's art as cover when no cover was supplied.
    if not image_url and names:
        cursor.execute(
            "SELECT image_uris FROM cards WHERE name = ? "
            "ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC LIMIT 1",
            (names[0],),
        )
        pick = cursor.fetchone()
        if pick:
            parsed = parse_optional(pick[0]) or {}
            img = parsed.get('art_crop') or parsed.get('normal')
            if img:
                cursor.execute('UPDATE decks SET image_url = ? WHERE id = ?', (img, deck_id))
    conn.commit()
    conn.close()
    return jsonify({
        'success': True,
        'deck_id': deck_id,
        'missing_cards': sorted(still_missing),
        'name': name,
    })

@app.route('/api/deck/<int:deck_id>/rename', methods=['POST'])
def deck_rename_api(deck_id):
    """Rename a deck (used by the click-to-edit title on the deck builder)."""
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'success': False, 'message': 'Deck name is required'}), 400
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM decks WHERE id = ?', (deck_id,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({'success': False, 'message': 'Deck not found'}), 404
    cursor.execute(
        'UPDATE decks SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (name, deck_id),
    )
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'name': name})


@app.route('/api/deck_advanced_search')
def deck_advanced_search_api():
    """Advanced card search results for the deck builder's search panel."""
    res = run_card_search(request.args, per_page=60)
    results = []
    for r in res['results']:
        img = r.get('image_uris') or {}
        if not isinstance(img, dict):
            img = {}
        image = img.get('small') or img.get('normal')
        if not image:
            for face in (r.get('card_faces') or []):
                face_img = (face or {}).get('image_uris') or {}
                image = face_img.get('small') or face_img.get('normal')
                if image:
                    break
        own = (r.get('qty_regular') or 0) + (r.get('qty_foil') or 0)
        results.append({
            'id': r.get('id'),
            'name': r.get('name') or '',
            'mana_cost': r.get('mana_cost') or '',
            'type_line': r.get('type_line') or '',
            'oracle_text': r.get('oracle_text') or '',
            'abilities': [],
            'own': own,
            'price': r.get('price'),
            'image': image,
        })
    card_ids = [r['id'] for r in results if r.get('id')]
    if card_ids:
        conn = sqlite3.connect(DATABASE)
        placeholders = ','.join('?' for _ in card_ids)
        keywords_by_id = {}
        for card_id, keyword in conn.execute(
                f'SELECT card_id, keyword FROM card_keywords '
                f'WHERE card_id IN ({placeholders})', card_ids):
            keywords_by_id.setdefault(card_id, []).append(keyword)
        conn.close()
        for r in results:
            r['abilities'] = keywords_by_id.get(r.get('id'), [])
    return jsonify({
        'results': results,
        'total_results': res['total_results'],
        'engine': res['engine'],
    })


@app.route('/deck/<int:deck_id>/edit')
def deck_edit(deck_id):
    """Editing now happens inline on the builder page."""
    return redirect(url_for('deck_view', deck_id=deck_id))

def get_deck_card_rows(cursor, deck_id, currency='USD'):
    """Rows for the deck builder: per (name, main/side) with best-printing details,
    ownership by name, price and image for the cover thumbnails."""
    cursor.execute('''
        SELECT dc.card_name, dc.quantity, dc.is_sideboard
        FROM deck_cards dc
        WHERE dc.deck_id = ?
        ORDER BY dc.is_sideboard, dc.card_name
    ''', (deck_id,))
    entries = cursor.fetchall()
    if not entries:
        return []
    # Normalize legacy "A-" deck names and merge duplicates per name/zone.
    totals = {}
    for raw_name, quantity, is_sideboard in entries:
        key = (normalize_card_name(raw_name), bool(is_sideboard))
        totals[key] = totals.get(key, 0) + quantity
    entries = [(name, quantity, is_sideboard)
               for (name, is_sideboard), quantity in totals.items()]
    names = list(dict.fromkeys(n for n, _, _ in entries))
    placeholders = ','.join('?' for _ in names)

    cursor.execute(f'''
        SELECT name, type_line, mana_cost, cmc, prices, image_uris, colors
        FROM cards
        WHERE name IN ({placeholders})
        ORDER BY name, (image_uris IS NULL OR image_uris = ''), created_at DESC
    ''', names)
    best = {}
    for name, type_line, mana_cost, cmc, prices, image_uris, colors in cursor.fetchall():
        if name in best:
            continue
        img = parse_optional(image_uris) or {}
        best[name] = {
            'name': name,
            'type_line': type_line,
            'mana_cost': mana_cost,
            'cmc': cmc or 0,
            'price': price_with_fallback(cursor, name, prices, False, currency),
            'image': img.get('art_crop') or img.get('normal') or img.get('small'),
            'colors': parse_optional(colors) or [],
        }

    cursor.execute(f'''
        SELECT c.name, COALESCE(SUM(uc.quantity), 0)
        FROM user_collection uc JOIN cards c ON c.id = uc.card_id
        WHERE c.name IN ({placeholders})
        GROUP BY c.name
    ''', names)
    owner = dict(cursor.fetchall())

    cursor.execute(f'SELECT DISTINCT name FROM cards WHERE name IN ({placeholders})', names)
    existing = {r[0] for r in cursor.fetchall()}

    rows = []
    for name, quantity, is_sideboard in entries:
        info = best.get(name, {'name': name, 'type_line': '', 'mana_cost': '', 'cmc': 0,
                               'price': None, 'image': None, 'colors': []})
        owned = owner.get(name, 0)
        missing = name not in existing
        rows.append({
            'name': name,
            'quantity': quantity,
            'is_sideboard': bool(is_sideboard),
            'type_line': info['type_line'] or 'Unknown',
            'mana_cost': info['mana_cost'] or '',
            'cmc': info['cmc'] or 0,
            'price': info['price'],
            'image': info['image'],
            'colors': info['colors'],
            'in_collection': owned,
            'fully_owned': (not missing) and owned >= quantity,
            'missing': missing,
        })
    return rows


DECK_TYPE_PLURAL = {
    'Creature': 'Creatures',
    'Planeswalker': 'Planeswalkers',
    'Battle': 'Battles',
    'Instant': 'Instants',
    'Sorcery': 'Sorceries',
    'Artifact': 'Artifacts',
    'Enchantment': 'Enchantments',
    'Land': 'Lands',
    'Kindred': 'Kindreds',
    'Tribal': 'Tribals',
    'Phenomenon': 'Phenomena',
    'Conspiracy': 'Conspiracies',
}
DECK_TYPE_ORDER = ['Creatures', 'Planeswalkers', 'Battles', 'Instants', 'Sorceries',
                   'Artifacts', 'Enchantments', 'Lands', 'Other']


def group_deck_rows_by_type(rows):
    """Group deck rows by the first type word (Creature -> Creatures, ...)."""
    buckets = {}
    for r in rows:
        first = (r['type_line'] or 'Unknown').split(' ')[0]
        title = DECK_TYPE_PLURAL.get(first, first + 's')
        buckets.setdefault(title, []).append(r)
    ordered = []
    seen = set()
    for title in DECK_TYPE_ORDER:
        if title in buckets:
            ordered.append({'title': title, 'rows': sorted(buckets[title], key=lambda r: r['name'].lower())})
            seen.add(title)
    for title, rs in buckets.items():
        if title not in seen:
            ordered.append({'title': title, 'rows': sorted(rs, key=lambda r: r['name'].lower())})
    return ordered


# Grouping modes offered by the deck builder, in the order they are listed in
# the UI. `type` is the default; unknown values fall back to it.
DECK_GROUP_MODES = ['type', 'color', 'cmc', 'name']
DECK_GROUP_LABELS = {
    'type': 'Type',
    'color': 'Color',
    'cmc': 'Mana value',
    'name': 'Card name',
}
MULTICOLOUR_TITLE = 'Multicoloured'
COLOURLESS_TITLE = 'Colourless'
UNKNOWN_TITLE = 'Unknown'


def _deck_row_sort_key(r):
    return (r['name'].lower(), r.get('cmc') or 0)


def _finish_groups(buckets, titles):
    """Turn {title: rows} into the ordered [{'title', 'rows'}] list the template
    expects, following `titles` and appending any leftover buckets in order."""
    ordered = []
    seen = set()
    for title in titles:
        if title in buckets:
            ordered.append({'title': title,
                            'rows': sorted(buckets[title], key=_deck_row_sort_key)})
            seen.add(title)
    for title, rs in buckets.items():
        if title not in seen:
            ordered.append({'title': title, 'rows': sorted(rs, key=_deck_row_sort_key)})
    return ordered


def _group_deck_rows_by_color(rows):
    """Single colours in WUBRG order, then Multicoloured, Colourless, Unknown.

    Cards the local database has no data for land in Unknown: their colours
    simply are not known here."""
    buckets = {}
    for r in rows:
        letters = [c for c in COLOR_ORDER if c in (r.get('colors') or [])]
        if r.get('missing'):
            title = UNKNOWN_TITLE
        elif len(letters) > 1:
            title = MULTICOLOUR_TITLE
        elif len(letters) == 1:
            title = COLOR_NAMES[COLOR_SYMBOLS[letters[0]]]
        else:
            title = COLOURLESS_TITLE
        buckets.setdefault(title, []).append(r)
    titles = [COLOR_NAMES[COLOR_SYMBOLS[c]] for c in COLOR_ORDER]
    titles += [MULTICOLOUR_TITLE, COLOURLESS_TITLE, UNKNOWN_TITLE]
    return _finish_groups(buckets, titles)


def _group_deck_rows_by_cmc(rows):
    """Mana value buckets 0..7+; cards unknown locally land in Unknown."""
    buckets = {}
    for r in rows:
        if r.get('missing'):
            title = UNKNOWN_TITLE
        else:
            cmc = int(r.get('cmc') or 0)
            title = f'Mana value {cmc}' if cmc < 7 else 'Mana value 7+'
        buckets.setdefault(title, []).append(r)
    titles = [f'Mana value {i}' for i in range(7)] + ['Mana value 7+', UNKNOWN_TITLE]
    return _finish_groups(buckets, titles)


def _group_deck_rows_by_name(rows):
    """Alphabetical buckets by first letter; anything else goes to '#'. Cards
    unknown locally are still grouped by the name typed into the deck."""
    buckets = {}
    for r in rows:
        first = (r['name'] or '')[:1].upper()
        title = first if first.isalpha() else '#'
        buckets.setdefault(title, []).append(r)
    titles = [chr(ord('A') + i) for i in range(26)] + ['#']
    return _finish_groups(buckets, titles)


def group_deck_rows(rows, mode='type'):
    """Group deck rows for the builder list. mode: type | color | cmc | name."""
    if mode == 'color':
        return _group_deck_rows_by_color(rows)
    if mode == 'cmc':
        return _group_deck_rows_by_cmc(rows)
    if mode == 'name':
        return _group_deck_rows_by_name(rows)
    return group_deck_rows_by_type(rows)


def deck_color_letters(cursor, deck_id):
    """Distinct WUBRG color letters across every card in a deck, in WUBRG order."""
    rows = cursor.execute(
        'SELECT card_name FROM deck_cards WHERE deck_id = ?', (deck_id,)
    ).fetchall()
    names = list(dict.fromkeys(normalize_card_name(name) for (name,) in rows if name))
    if not names:
        return ''
    placeholders = ','.join('?' for _ in names)
    letters = set()
    for (ci,) in cursor.execute(
            f'SELECT DISTINCT color_identity FROM cards WHERE name IN ({placeholders})',
            names).fetchall():
        for c in (parse_optional(ci) or []):
            if c in COLOR_ORDER:
                letters.add(c)
    return ''.join(sorted(letters, key=COLOR_ORDER.index)) if letters else ''


def deck_curve(rows):
    """Mana curve buckets (0..7+) weighted by quantity; main deck only."""
    counts = {}
    for r in rows:
        if r['is_sideboard']:
            continue
        bucket = '7+' if (r['cmc'] or 0) > 7 else str(int(r['cmc'] or 0))
        counts[bucket] = counts.get(bucket, 0) + r['quantity']
    if not counts:
        return []
    top = max(counts.values())
    return [{'label': b, 'count': counts[b], 'pct': round(counts[b] / top * 100)}
            for b in ['0', '1', '2', '3', '4', '5', '6', '7+'] if b in counts]

def validate_cards_in_database(card_names):
    """Check if all card names exist in the database"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        missing_cards = []
        for raw_name in card_names:
            card_name = normalize_card_name(raw_name)
            cursor.execute('SELECT COUNT(*) FROM cards WHERE name = ?', (card_name,))
            count = cursor.fetchone()[0]
            if count == 0:
                missing_cards.append(card_name)
        
        conn.close()
        return missing_cards
        
    except Exception as e:
        print(f"Error validating cards: {e}")
        return card_names  # Return all cards as missing if error

def rate_limited_response(error):
    """JSON error for routes that hit Scryfall's rate limit (same shape as other failures)."""
    return jsonify({'success': False, 'message': str(error)})


@app.errorhandler(ScryfallRateLimited)
def handle_scryfall_rate_limited(error):
    return rate_limited_response(error)


def sync_missing_cards_from_scryfall(card_names):
    """Try to fetch cards not yet in the local database from Scryfall and store them.

    Returns the names that still couldn't be found (invalid names or Scryfall errors).
    Raises ScryfallRateLimited when Scryfall keeps answering HTTP 429.
    """
    still_missing = []
    for i in range(0, len(card_names), 75):
        batch = [normalize_card_name(name) for name in card_names[i:i + 75]]
        try:
            response = scryfall_client.request(
                'POST', '/cards/collection',
                json={'identifiers': [{'name': name} for name in batch]},
            )
            response.raise_for_status()
            result = response.json()

            for card_data in result.get('data', []):
                store_single_card(card_data)

            still_missing.extend(item['name'] for item in result.get('not_found', []) if 'name' in item)
        except ScryfallRateLimited:
            # Not "card not found": let the route tell the user to try later.
            raise
        except Exception as e:
            print(f"Error syncing cards from Scryfall: {e}")
            still_missing.extend(batch)

    return still_missing


def _card_needs_a_prefix_fix(name, card_faces_json):
    """True when the stored card name or any stored face name carries "A-"."""
    if normalize_card_name(name or '') != (name or ''):
        return True
    if not card_faces_json:
        return False
    try:
        faces = json.loads(card_faces_json)
    except (json.JSONDecodeError, TypeError):
        raw = str(card_faces_json)
        return raw.lstrip().startswith('A-') or ' A-' in raw
    if isinstance(faces, list):
        return any(
            isinstance(face, dict)
            and normalize_card_name(face.get('name') or '') != (face.get('name') or '')
            for face in faces
        )
    return False


def backfill_a_prefix_cards():
    """Re-fetch stored cards whose names still carry the "A-" prefix by Scryfall id.

    Each affected row is re-fetched through get_card_from_scryfall and stored
    through the normalized single-card ingest path (store_single_card), which
    corrects the name, card_faces and all card data while preserving the row's
    original created_at. When Scryfall no longer serves the card (Arena "A-"
    cards answer 404), the stored row is repaired in place: its name and face
    names are normalized and all stored data (images, text, timestamps) kept.
    Legacy deck card names referencing the old "A-" name are normalized too
    (merging duplicates). Idempotent: a second run finds nothing left to fetch
    or write.
    """
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, created_at, name, card_faces FROM cards "
        "WHERE name LIKE 'A-%' OR card_faces LIKE '%A-%'"
    )
    affected = [row for row in cursor.fetchall()
                if _card_needs_a_prefix_fix(row[2], row[3])]
    cursor.execute(
        "SELECT id, deck_id, card_name, quantity, is_sideboard "
        "FROM deck_cards WHERE card_name LIKE 'A-%'"
    )
    deck_rows = cursor.fetchall()
    conn.close()

    refetched = 0
    repaired = 0
    failed = []
    for card_id, created_at, name, faces_json in affected:
        card_data = get_card_from_scryfall(card_id)
        if card_data:
            store_single_card(card_data)
            # INSERT OR REPLACE resets created_at; keep the original timestamp so
            # the row is corrected in place without changing best-card tie-breaking.
            if created_at:
                conn = sqlite3.connect(DATABASE)
                conn.execute('UPDATE cards SET created_at = ? WHERE id = ?', (created_at, card_id))
                conn.commit()
                conn.close()
            refetched += 1
            continue

        # Scryfall has no record of this card: normalize the stored row in place.
        new_name = normalize_card_name(name or '')
        new_faces = faces_json
        if faces_json:
            try:
                faces = json.loads(faces_json)
            except (json.JSONDecodeError, TypeError):
                faces = None
            if isinstance(faces, list):
                new_faces = json.dumps(normalize_card_faces(faces))
            else:
                new_faces = normalize_card_name(faces_json)
        conn = sqlite3.connect(DATABASE)
        try:
            conn.execute(
                'UPDATE cards SET name = ?, card_faces = ? WHERE id = ?',
                (new_name, new_faces, card_id)
            )
            conn.commit()
            repaired += 1
        except sqlite3.Error:
            failed.append(card_id)
        finally:
            conn.close()

    updated = refetched + repaired

    deck_cards_updated = 0
    if deck_rows:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        for row_id, deck_id, old_name, quantity, is_sideboard in deck_rows:
            new_name = normalize_card_name(old_name)
            if new_name == old_name:
                continue
            existing = cursor.execute(
                'SELECT id FROM deck_cards WHERE deck_id = ? AND card_name = ? '
                'AND is_sideboard = ? AND id != ?',
                (deck_id, new_name, is_sideboard, row_id)
            ).fetchone()
            if existing:
                cursor.execute(
                    'UPDATE deck_cards SET quantity = quantity + ? WHERE id = ?',
                    (quantity, existing[0])
                )
                cursor.execute('DELETE FROM deck_cards WHERE id = ?', (row_id,))
            else:
                cursor.execute(
                    'UPDATE deck_cards SET card_name = ? WHERE id = ?', (new_name, row_id)
                )
            deck_cards_updated += 1
        conn.commit()
        conn.close()

    return {'updated': updated, 'refetched': refetched, 'repaired': repaired,
            'failed': failed, 'deck_cards_updated': deck_cards_updated}


def parse_decklist_text(text):
    """Parse decklist text into card list"""
    cards = []
    if not text.strip():
        return cards
    
    for line in text.strip().split('\n'):
        line = line.strip()
        if not line:
            continue
            
        # Try to parse "quantity cardname" format
        parts = line.split(' ', 1)
        if len(parts) == 2 and parts[0].isdigit():
            try:
                quantity = int(parts[0])
                card_name = normalize_card_name(parts[1].strip())
                if card_name:
                    cards.append({'name': card_name, 'quantity': quantity})
            except ValueError:
                # If first part isn't a number, treat whole line as card name with qty 1
                cards.append({'name': normalize_card_name(line), 'quantity': 1})
        else:
            # If no quantity specified, assume 1
            cards.append({'name': normalize_card_name(line), 'quantity': 1})
    
    return cards

BULK_ADD_QTY_RE = re.compile(r'^(\d+)\s+(.*)$')


def parse_bulk_add_line(line):
    """Parse one Bulk Add line: '[qty] Name [(SET)] [number] [*F*]'.

    Returns None for blank/comment lines, else a dict with quantity, name_part,
    set_code, collector_number and is_foil.
    """
    line = (line or '').strip()
    if not line or line.startswith('#'):
        return None
    is_foil = '*F*' in line
    line = line.replace('*F*', '').strip()

    quantity = 1
    m = BULK_ADD_QTY_RE.match(line)
    if m:
        qty = int(m.group(1))
        if qty <= 0:
            return None
        quantity = qty
        line = m.group(2).strip()

    set_code = None
    number = None
    m = re.match(r'^(.*)\s+\(([A-Za-z0-9]+)\)\s*([0-9]*)\s*$', line)
    if m and m.group(1).strip():
        name_part = m.group(1).strip()
        set_code = m.group(2).upper()
        number = m.group(3) or None
    else:
        name_part = line
    if not name_part or not re.search(r'[A-Za-z]', name_part):
        return None
    return {'quantity': quantity, 'name_part': name_part,
            'set_code': set_code, 'collector_number': number, 'is_foil': is_foil}


def resolve_bulk_add_card(name_part, set_code=None, collector_number=None):
    """Resolve a parsed bulk-add line fragment to the best matching card row."""
    name_part = normalize_card_name(name_part)
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    if set_code and collector_number:
        cursor.execute('''
            SELECT id, name, set_code FROM cards
            WHERE name = ? COLLATE NOCASE AND set_code = ? AND collector_number = ?
            LIMIT 1
        ''', (name_part, set_code, collector_number))
    elif set_code:
        cursor.execute('''
            SELECT id, name, set_code FROM cards
            WHERE name = ? COLLATE NOCASE AND set_code = ?
            ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC
            LIMIT 1
        ''', (name_part, set_code))
    else:
        cursor.execute('''
            SELECT id, name, set_code FROM cards
            WHERE name = ? COLLATE NOCASE
            ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC
            LIMIT 1
        ''', (name_part,))
    row = cursor.fetchone()
    conn.close()
    return row


@app.route('/api/resolve_cards', methods=['POST'])
def resolve_cards_api():
    """Parse + resolve Bulk Add lines into a preview list for the add-cards modal."""
    data = request.get_json() or {}
    lines = data.get('lines') or []
    force_foil = bool(data.get('force_foil'))
    rows = []
    for line in lines:
        parsed = parse_bulk_add_line(line)
        if parsed is None:
            continue
        is_foil = parsed['is_foil'] or force_foil
        card = resolve_bulk_add_card(parsed['name_part'], parsed['set_code'],
                                     parsed['collector_number'])
        note = None
        if not card and parsed['set_code']:
            card = resolve_bulk_add_card(parsed['name_part'])
            if card:
                note = f'Printing ({parsed["set_code"]}) not found locally; matched {card[2]} instead'
        if not card:
            rows.append({'ok': False, 'line': line.strip(), 'quantity': parsed['quantity'],
                         'is_foil': is_foil, 'message': 'Not found',
                         'name_part': parsed['name_part']})
            continue
        rows.append({'ok': True, 'line': line.strip(), 'card_id': card[0],
                     'name': card[1], 'set_code': card[2],
                     'quantity': parsed['quantity'], 'is_foil': is_foil,
                     'note': note})
    total = sum(r['quantity'] for r in rows if r['ok'])
    return jsonify({'success': True, 'rows': rows, 'total': total})


@app.route('/bulk_add', methods=['POST'])
def bulk_add_route():
    """Add resolved cards to a binder (additive; merges into existing rows)."""
    data = request.get_json() or {}
    group_id = data.get('group_id')
    cards = data.get('cards') or []
    if group_id is None:
        return jsonify({'success': False, 'message': 'No target binder selected'})
    conn = sqlite3.connect(DATABASE)
    if not conn.execute('SELECT 1 FROM collection_groups WHERE id = ?', (group_id,)).fetchone():
        conn.close()
        return jsonify({'success': False, 'message': 'Binder not found'}), 404
    conn.close()

    added = 0
    for item in cards:
        card_id = item.get('card_id')
        qty = int(item.get('quantity', 1))
        is_foil = bool(item.get('is_foil', False))
        if not card_id or qty <= 0:
            continue
        add_to_collection(card_id, qty, is_foil, group_id=group_id)
        added += 1
    return jsonify({'success': True, 'added': added,
                    'message': f'Added {added} card{"s" if added != 1 else ""}'})

@app.route('/update_deck', methods=['POST'])
def update_deck():
    """Create or update a deck with validation"""
    try:
        data = request.form
        deck_id = data.get('deck_id') or None
        deck_id = int(deck_id) if deck_id else None
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        format_name = data.get('format', '').strip()
        main_deck_text = data.get('main_deck_text', '').strip()
        sideboard_text = data.get('sideboard_text', '').strip()
        image_url = (data.get('image_url') or '').strip() or None

        if not name:
            return jsonify({'success': False, 'message': 'Deck name is required'})

        # Metadata-only save (edit modal): update the header fields, leave cards alone.
        if 'main_deck_text' not in data and 'sideboard_text' not in data:
            if not deck_id:
                return jsonify({'success': False, 'message': 'Deck ID is required'})
            conn = sqlite3.connect(DATABASE)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE decks
                SET name = ?, description = ?, format = ?, image_url = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (name, description, format_name, image_url, deck_id))
            upload = request.files.get('image_file')
            if upload and upload.filename:
                saved_url = save_deck_image(upload, deck_id, name)
                if saved_url:
                    cursor.execute('UPDATE decks SET image_url = ? WHERE id = ?', (saved_url, deck_id))
            conn.commit()
            conn.close()
            return jsonify({'success': True, 'message': 'Deck updated', 'deck_id': deck_id,
                            'missing_cards': []})

        # Parse deck lists
        main_deck = parse_decklist_text(main_deck_text)
        sideboard = parse_decklist_text(sideboard_text)

        # Get all unique card names for validation
        all_card_names = set()
        for card in main_deck + sideboard:
            all_card_names.add(card['name'])

        # Validate cards exist in database, syncing any missing ones from Scryfall
        missing_cards = validate_cards_in_database(list(all_card_names))
        if missing_cards:
            missing_cards = sync_missing_cards_from_scryfall(missing_cards)

        # Drop any cards that still can't be found
        missing_set = set(missing_cards)
        main_deck = [card for card in main_deck if card['name'] not in missing_set]
        sideboard = [card for card in sideboard if card['name'] not in missing_set]

        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()

        if deck_id:
            # Update existing deck
            cursor.execute('''
                UPDATE decks
                SET name = ?, description = ?, format = ?, image_url = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (name, description, format_name, image_url, deck_id))

            # Delete existing deck cards
            cursor.execute('DELETE FROM deck_cards WHERE deck_id = ?', (deck_id,))
        else:
            # Create new deck
            cursor.execute('''
                INSERT INTO decks (name, description, format, image_url)
                VALUES (?, ?, ?, ?)
            ''', (name, description, format_name, image_url))
            deck_id = cursor.lastrowid

        upload = request.files.get('image_file')
        if upload and upload.filename:
            saved_url = save_deck_image(upload, deck_id, name)
            if saved_url:
                image_url = saved_url
                cursor.execute('UPDATE decks SET image_url = ? WHERE id = ?', (image_url, deck_id))

        # Insert main deck cards
        for card in main_deck:
            cursor.execute('''
                INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                VALUES (?, ?, ?, FALSE)
            ''', (deck_id, card['name'], card['quantity']))
        
        # Insert sideboard cards
        for card in sideboard:
            cursor.execute('''
                INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                VALUES (?, ?, ?, TRUE)
            ''', (deck_id, card['name'], card['quantity']))
        
        conn.commit()
        conn.close()
        
        action = 'updated' if data.get('deck_id') else 'created'
        return jsonify({
            'success': True,
            'message': f'Deck {action} successfully',
            'deck_id': deck_id,
            'missing_cards': missing_cards
        })
        
    except ScryfallRateLimited as e:
        return rate_limited_response(e)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error saving deck: {str(e)}'})

if __name__ == '__main__':
    init_db()

    host = os.getenv('HOST', '127.0.0.1')
    port = int(os.getenv('PORT', 5001))
    debug = os.getenv('DEBUG', 'False').lower() in ('true', '1', 'yes', 'on')
    app.run(debug=debug, host=host, port=port)
