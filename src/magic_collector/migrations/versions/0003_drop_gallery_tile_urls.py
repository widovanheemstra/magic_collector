"""Clear tile images that point at the removed bundled card gallery.

Revision ID: 0003_drop_gallery_tile_urls
Revises: 0002_tile_image_card_id
Create Date: 2026-12-29

The project used to ship 45 Wizards card images in ``static/group_gallery/``.
They are gone, so any deck or binder tile that still points at one would show
a broken image. Setting the URL to NULL gives the default tile.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_drop_gallery_tile_urls"
down_revision = "0002_tile_image_card_id"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    for table in ("decks", "collection_groups"):
        bind.execute(
            sa.text(
                f"UPDATE {table} SET image_url = NULL, image_card_id = NULL "
                "WHERE image_url LIKE '%/static/group_gallery/%'"
            )
        )


def downgrade():
    pass
