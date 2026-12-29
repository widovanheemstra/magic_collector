"""Remember which card a binder or deck tile image came from.

Revision ID: 0002_tile_image_card_id
Revises: 0001_baseline
Create Date: 2026-12-29

Adds ``collection_groups.image_card_id`` (``decks.image_card_id`` already exists
in the baseline) and backfills both columns from Scryfall image URLs.
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0002_tile_image_card_id"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


# A frozen copy of domain.card_images.card_id_from_image_url: a historical
# migration must not change when the app's rule does.
_SCRYFALL_IMAGE = re.compile(
    r"^https?://(?:cards|img)\.scryfall\.(?:io|com)/[^?#]*?/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.[a-z]+(?:[?#].*)?$",
    re.IGNORECASE,
)


def card_id_from_image_url(url):
    match = _SCRYFALL_IMAGE.match(url.strip())
    return match.group(1).lower() if match else None


def upgrade():
    op.add_column("collection_groups", sa.Column("image_card_id", sa.Text()))
    bind = op.get_bind()
    for table in ("decks", "collection_groups"):
        rows = bind.execute(
            sa.text(f"SELECT id, image_url FROM {table} WHERE image_url IS NOT NULL")
        ).fetchall()
        for row_id, url in rows:
            card_id = card_id_from_image_url(url)
            if card_id:
                bind.execute(
                    sa.text(f"UPDATE {table} SET image_card_id = :c WHERE id = :i"),
                    {"c": card_id, "i": row_id},
                )


def downgrade():
    with op.batch_alter_table("collection_groups") as batch:
        batch.drop_column("image_card_id")
