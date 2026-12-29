"""Remember which card a binder or deck tile image came from.

Revision ID: 0002_tile_image_card_id
Revises: 0001_baseline
Create Date: 2026-12-29

Adds ``collection_groups.image_card_id`` (``decks.image_card_id`` already exists
in the baseline) and backfills both columns from Scryfall image URLs.
"""
import sqlalchemy as sa
from alembic import op

from magic_collector.domain.card_images import card_id_from_image_url

revision = '0002_tile_image_card_id'
down_revision = '0001_baseline'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('collection_groups', sa.Column('image_card_id', sa.Text()))
    bind = op.get_bind()
    for table in ('decks', 'collection_groups'):
        rows = bind.execute(sa.text(
            f'SELECT id, image_url FROM {table} WHERE image_url IS NOT NULL')).fetchall()
        for row_id, url in rows:
            card_id = card_id_from_image_url(url)
            if card_id:
                bind.execute(
                    sa.text(f'UPDATE {table} SET image_card_id = :c WHERE id = :i'),
                    {'c': card_id, 'i': row_id})


def downgrade():
    with op.batch_alter_table('collection_groups') as batch:
        batch.drop_column('image_card_id')
