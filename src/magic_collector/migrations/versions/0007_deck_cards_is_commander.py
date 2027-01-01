"""Mark the commander rows of a deck.

Revision ID: 0007_deck_cards_is_commander
Revises: 0006_cards_set_code_index
Create Date: 2027-01-01

Adds ``deck_cards.is_commander`` (deck-builder-fixes 02). The identity check no
longer guesses the commander from the list; the owner marks it. No backfill: the
owner marks the commanders of existing decks by hand.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_deck_cards_is_commander"
down_revision = "0006_cards_set_code_index"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "deck_cards",
        sa.Column("is_commander", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
    )


def downgrade():
    with op.batch_alter_table("deck_cards") as batch:
        batch.drop_column("is_commander")
