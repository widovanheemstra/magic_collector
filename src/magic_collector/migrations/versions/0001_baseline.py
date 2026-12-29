"""Baseline: the schema ``init_db()`` produced before Alembic.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-29

Existing databases are adopted with ``magic-collector db upgrade``, which stamps
this revision instead of running it. On an empty database it creates the tables
and the default "My Collection" binder.
"""

from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

TABLES_AND_INDEXES = [
    """CREATE TABLE sets (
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
)""",
    """CREATE TABLE cards (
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
        prices_updated_at TEXT,
        FOREIGN KEY (set_id) REFERENCES sets (id)
)""",
    """CREATE TABLE card_keywords (
        card_id TEXT NOT NULL,
        keyword TEXT NOT NULL,
        PRIMARY KEY (card_id, keyword),
        FOREIGN KEY (card_id) REFERENCES cards (id)
)""",
    """CREATE TABLE card_legalities_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card_id TEXT,
        format_name TEXT,
        legality_status TEXT,
        recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (card_id) REFERENCES cards (id)
)""",
    """CREATE TABLE card_prices_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card_id TEXT,
        price_type TEXT,
        price_value TEXT,
        currency TEXT,
        recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (card_id) REFERENCES cards (id)
)""",
    """CREATE TABLE user_collection (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card_id TEXT,
        quantity INTEGER DEFAULT 1,
        is_foil BOOLEAN DEFAULT FALSE,
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (card_id) REFERENCES cards (id),
        UNIQUE(card_id, is_foil)
)""",
    """CREATE TABLE decks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        format TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        image_url TEXT,
        image_card_id TEXT
)""",
    """CREATE TABLE deck_cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        deck_id INTEGER,
        card_name TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1,
        is_sideboard BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (deck_id) REFERENCES decks (id) ON DELETE CASCADE
)""",
    """CREATE TABLE collection_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        image_url TEXT,
        set_code TEXT UNIQUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (set_code) REFERENCES sets (code)
)""",
    """CREATE TABLE binder_cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_id INTEGER NOT NULL,
        card_id TEXT NOT NULL,
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (group_id) REFERENCES collection_groups (id) ON DELETE CASCADE,
        FOREIGN KEY (card_id) REFERENCES cards (id),
        UNIQUE(group_id, card_id)
)""",
    """CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT
)""",
    """CREATE INDEX idx_cards_name ON cards (name)""",
    """CREATE INDEX idx_cards_set_id ON cards (set_id)""",
    """CREATE INDEX idx_deck_cards_deck_id ON deck_cards (deck_id)""",
    """CREATE INDEX idx_user_collection_card_id ON user_collection (card_id)""",
    """CREATE INDEX idx_binder_cards_group_id ON binder_cards (group_id)""",
    """CREATE INDEX idx_binder_cards_card_id ON binder_cards (card_id)""",
    """CREATE INDEX idx_card_legalities_history_card_id ON card_legalities_history (card_id)""",
    """CREATE INDEX idx_card_prices_history_card_id ON card_prices_history (card_id)""",
]


def upgrade() -> None:
    for statement in TABLES_AND_INDEXES:
        op.execute(statement)
    op.execute("INSERT INTO collection_groups (name) VALUES ('My Collection')")


def downgrade() -> None:
    raise NotImplementedError("the baseline cannot be downgraded")
