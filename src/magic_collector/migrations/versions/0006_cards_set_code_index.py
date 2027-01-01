"""Index cards by set code.

Revision ID: 0006_cards_set_code_index
Revises: 0005_owner_id
Create Date: 2027-01-01

The set pages and the search set filter look cards up by ``set_code``; without
an index each of those reads scans the whole ``cards`` table (ADR 0010).
"""

from alembic import op

revision = "0006_cards_set_code_index"
down_revision = "0005_owner_id"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("idx_cards_set_code", "cards", ["set_code"])


def downgrade():
    op.drop_index("idx_cards_set_code", table_name="cards")
