"""Per-user collections, binders, decks and settings (ticket 29).

Revision ID: 0005_owner_id
Revises: 0004_users
Create Date: 2026-12-29

Adds ``owner_id`` (FK users, NOT NULL) to ``user_collection``,
``collection_groups``, ``decks`` and ``settings``. Every existing row goes to
the first user. When there is no user yet, a built-in ``local`` user (no
password, admin) is created for them: it is the user of
``AUTH_MODE=local-single-user``, and in accounts mode it can be given a
password with ``magic-collector set-password local``.

Uniqueness becomes per owner: one pool row per (owner, card, finish), one set
group per (owner, set), and settings are keyed by (owner, key). Binder
memberships and deck cards are owned through their parent row.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_owner_id"
down_revision = "0004_users"
branch_labels = None
depends_on = None

LOCAL_USERNAME = "local"
# Names for the constraints the baseline created without a name, so batch mode can drop them.
NAMING = {"uq": "uq_%(table_name)s_%(column_0_name)s"}
OWNED = ("user_collection", "collection_groups", "decks")


def _first_user_id(bind) -> int:
    user_id = bind.execute(sa.text("SELECT MIN(id) FROM users")).scalar()
    if user_id is None:
        bind.execute(
            sa.text(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (:name, NULL, TRUE)"
            ),
            {"name": LOCAL_USERNAME},
        )
        user_id = bind.execute(sa.text("SELECT MIN(id) FROM users")).scalar()
    return int(user_id)


def upgrade():
    bind = op.get_bind()
    owner = _first_user_id(bind)
    for table in OWNED:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
        bind.execute(sa.text(f"UPDATE {table} SET owner_id = :owner"), {"owner": owner})  # noqa: S608

    with op.batch_alter_table("user_collection", naming_convention=NAMING) as batch:
        batch.alter_column("owner_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key("fk_user_collection_owner", "users", ["owner_id"], ["id"])
        batch.drop_constraint("uq_user_collection_card_id", type_="unique")
        batch.create_unique_constraint(
            "uq_user_collection_owner_card_finish", ["owner_id", "card_id", "is_foil"]
        )

    with op.batch_alter_table("collection_groups", naming_convention=NAMING) as batch:
        batch.alter_column("owner_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key("fk_collection_groups_owner", "users", ["owner_id"], ["id"])
        batch.drop_constraint("uq_collection_groups_set_code", type_="unique")
        batch.create_unique_constraint("uq_collection_groups_owner_set", ["owner_id", "set_code"])

    with op.batch_alter_table("decks") as batch:
        batch.alter_column("owner_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key("fk_decks_owner", "users", ["owner_id"], ["id"])
        batch.create_index("idx_decks_owner_id", ["owner_id"])

    # settings gets a new primary key (owner_id, key): rebuild it by hand.
    op.create_table(
        "_settings_new",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text()),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.PrimaryKeyConstraint("owner_id", "key", name="pk_settings"),
    )
    bind.execute(
        sa.text(
            "INSERT INTO _settings_new (key, value, owner_id) "
            "SELECT key, value, :owner FROM settings WHERE key IS NOT NULL"
        ),
        {"owner": owner},
    )
    op.drop_table("settings")
    op.rename_table("_settings_new", "settings")


def downgrade():
    raise NotImplementedError("0005 cannot be undone: rows of several users cannot be merged")
