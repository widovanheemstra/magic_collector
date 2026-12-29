"""User accounts (ticket 28).

Revision ID: 0004_users
Revises: 0003_drop_gallery_tile_urls
Create Date: 2026-12-29

Adds the ``users`` table. Ownership of collections, binders, decks and
settings follows in 0005 (ticket 29).
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_users"
down_revision = "0003_drop_gallery_tile_urls"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("email", sa.Text()),
        sa.Column("password_hash", sa.Text()),
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("created_at", sa.TIMESTAMP(), server_default=sa.text("(CURRENT_TIMESTAMP)")),
        sa.Column("last_login_at", sa.TIMESTAMP()),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sqlite_autoincrement=True,
    )


def downgrade():
    op.drop_table("users")
