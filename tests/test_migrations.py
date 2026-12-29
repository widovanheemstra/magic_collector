"""Alembic baseline, adopting a pre-Alembic database, and the CLI (ticket 12)."""

import importlib.util
import logging
import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from magic_collector import Settings, create_app, db, migrate
from magic_collector.cli import main
from magic_collector.schema import metadata


@pytest.fixture(autouse=True)
def restore_app_globals(monkeypatch):
    """create_app() points the engine global at its database; put it back afterwards."""
    monkeypatch.setattr(db, "_engine", db._engine)


def _load_baseline():
    path = migrate.MIGRATIONS_DIR / "versions" / "0001_baseline.py"
    spec = importlib.util.spec_from_file_location("baseline_0001", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _url(tmp_path, name="m.db"):
    return f"sqlite:///{tmp_path / name}"


def _tables(path):
    with closing(sqlite3.connect(path)) as conn:
        return {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }


def _build_pre_alembic_database(path):
    """The schema the old init_db() created, with some data in it."""
    with closing(sqlite3.connect(path)) as conn:
        for statement in _load_baseline().TABLES_AND_INDEXES:
            conn.execute(statement)
        conn.execute("INSERT INTO collection_groups (name) VALUES ('My Collection')")
        conn.execute("INSERT INTO sets (id, code, name) VALUES ('S1', 'tst', 'Test Set')")
        conn.execute("INSERT INTO cards (id, name, set_id) VALUES ('c1', 'Ember Bolt', 'S1')")
        conn.execute("INSERT INTO user_collection (card_id, quantity, is_foil) VALUES ('c1', 3, 0)")
        conn.commit()


def _dump(path):
    with closing(sqlite3.connect(path)) as conn:
        return {
            t: conn.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
            for t in sorted(_tables(path) - {"alembic_version"})
        }


def test_upgrade_on_an_empty_database_creates_the_schema_and_my_collection(tmp_path):
    url = _url(tmp_path)

    assert migrate.upgrade_database(url) == "upgraded"

    assert _tables(tmp_path / "m.db") == {t.name for t in metadata.sorted_tables} | {
        "alembic_version"
    }
    with closing(sqlite3.connect(tmp_path / "m.db")) as conn:
        assert conn.execute("SELECT name FROM collection_groups").fetchall() == [("My Collection",)]
    assert migrate.is_current(url)


def test_migrated_schema_matches_the_sqlalchemy_metadata(tmp_path):
    """The equivalent of `alembic check`: no differences after upgrade head."""
    url = _url(tmp_path)
    migrate.upgrade_database(url)
    with db.engine_for(url).connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), metadata)
    assert diff == []


def test_upgrade_is_idempotent(tmp_path):
    url = _url(tmp_path)
    migrate.upgrade_database(url)
    migrate.upgrade_database(url)
    with closing(sqlite3.connect(tmp_path / "m.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM collection_groups").fetchone()[0] == 1


def test_upgrade_adopts_a_pre_alembic_database_without_touching_data(tmp_path):
    path = tmp_path / "m.db"
    _build_pre_alembic_database(path)
    before = _dump(path)

    assert migrate.upgrade_database(_url(tmp_path)) == "adopted"

    after = _dump(path)
    # Revision 0002 appends collection_groups.image_card_id (NULL here); nothing else changes.
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT image_card_id FROM collection_groups").fetchall() == [(None,)]
    # 0005 (ticket 29) appends owner_id and gives every row to a new built-in "local" user.
    users = after.pop("users")  # added by 0004 (ticket 28)
    assert [(u[0], u[1], u[3]) for u in users] == [(1, "local", None)]
    for table in ("collection_groups", "user_collection"):
        assert {row[-1] for row in after[table]} == {1}
        after[table] = [row[:-1] for row in after[table]]
    after["collection_groups"] = [row[:-1] for row in after["collection_groups"]]
    assert after == before
    assert migrate.is_current(_url(tmp_path))


def test_a_database_with_the_old_grouped_layout_is_refused(tmp_path):
    path = tmp_path / "m.db"
    _build_pre_alembic_database(path)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("DROP TABLE user_collection")
        conn.execute(
            "CREATE TABLE user_collection (id INTEGER PRIMARY KEY, group_id INTEGER, "
            "card_id TEXT, quantity INTEGER, is_foil BOOLEAN)"
        )
        conn.commit()

    with pytest.raises(migrate.MigrationError, match="grouped layout"):
        migrate.upgrade_database(_url(tmp_path))
    assert "alembic_version" not in _tables(path)


def test_cli_db_upgrade_creates_the_database(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", _url(tmp_path, "cli.db"))

    assert main(["db", "upgrade"]) == 0

    assert "is at revision" in capsys.readouterr().out
    assert "cards" in _tables(tmp_path / "cli.db")


def test_cli_db_upgrade_reports_adoption(tmp_path, monkeypatch, capsys):
    _build_pre_alembic_database(tmp_path / "cli.db")
    monkeypatch.setenv("DATABASE_URL", _url(tmp_path, "cli.db"))

    assert main(["db", "upgrade"]) == 0

    assert "adopted" in capsys.readouterr().out


def test_cli_db_upgrade_exits_1_for_an_unsupported_old_database(tmp_path, monkeypatch, capsys):
    with closing(sqlite3.connect(tmp_path / "cli.db")) as conn:
        conn.execute("CREATE TABLE cards (id TEXT)")
        conn.commit()
    monkeypatch.setenv("DATABASE_URL", _url(tmp_path, "cli.db"))

    assert main(["db", "upgrade"]) == 1
    assert "Cannot upgrade" in capsys.readouterr().err


def test_run_refuses_to_start_on_a_database_that_is_behind(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", _url(tmp_path, "behind.db"))

    assert main(["run"]) == 1

    assert "magic-collector db upgrade" in capsys.readouterr().err


def test_create_app_logs_a_clear_error_when_the_database_is_behind(tmp_path, monkeypatch, caplog):
    with caplog.at_level(logging.ERROR):
        create_app(Settings(_env_file=None, database_url=_url(tmp_path, "behind.db")))

    assert "magic-collector db upgrade" in caplog.text


def test_adopting_an_old_database_backfills_tile_card_ids_from_scryfall_urls(tmp_path):
    card_id = "0a1b2c3d-1111-4222-8333-444455556666"
    art = f"https://cards.scryfall.io/art_crop/front/0/a/{card_id}.jpg?1700000000"
    path = tmp_path / "m.db"
    _build_pre_alembic_database(path)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("INSERT INTO decks (name, image_url) VALUES (?, ?)", ("Scry", art))
        conn.execute(
            "INSERT INTO decks (name, image_url) VALUES (?, ?)", ("Own", "/static/uploads/a.png")
        )
        conn.execute(
            "INSERT INTO collection_groups (name, image_url) VALUES (?, ?)", ("Binder", art)
        )
        conn.commit()

    migrate.upgrade_database(_url(tmp_path))

    with closing(sqlite3.connect(path)) as conn:
        assert dict(conn.execute("SELECT name, image_card_id FROM decks")) == {
            "Scry": card_id,
            "Own": None,
        }
        assert dict(conn.execute("SELECT name, image_card_id FROM collection_groups")) == {
            "My Collection": None,
            "Binder": card_id,
        }


def test_gallery_tile_urls_fall_back_to_the_default_tile(tmp_path):
    path = tmp_path / "g.db"
    url = _url(tmp_path, "g.db")
    command.upgrade(migrate._config(url), "0002_tile_image_card_id")
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            "INSERT INTO collection_groups (name, image_url) VALUES ('Old', '/static/group_gallery/x.jpg')"
        )
        conn.execute(
            "INSERT INTO collection_groups (name, image_url) VALUES ('Mine', '/static/group_images/m.png')"
        )
        conn.commit()
    migrate.upgrade_database(url)
    with closing(sqlite3.connect(path)) as conn:
        rows = dict(
            conn.execute(
                "SELECT name, image_url FROM collection_groups WHERE name IN ('Old','Mine')"
            )
        )
    assert rows == {"Old": None, "Mine": "/static/group_images/m.png"}


def test_owner_migration_keeps_an_existing_first_user_and_settings(tmp_path):
    """0005 gives every row to the first user, and keys settings by (owner, key)."""
    path = tmp_path / "m.db"
    url = _url(tmp_path)
    command.upgrade(migrate._config(url), "0004_users")
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("INSERT INTO users (id, username, is_admin) VALUES (7, 'owner', 1)")
        conn.execute("INSERT INTO settings (key, value) VALUES ('theme', 'dark')")
        conn.execute("INSERT INTO decks (name) VALUES ('Burn')")
        conn.commit()

    command.upgrade(migrate._config(url), "head")

    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT username FROM users").fetchall() == [("owner",)]
        assert conn.execute("SELECT key, value, owner_id FROM settings").fetchall() == [
            ("theme", "dark", 7)
        ]
        assert conn.execute("SELECT owner_id FROM decks").fetchall() == [(7,)]
        assert conn.execute("SELECT owner_id FROM collection_groups").fetchall() == [(7,)]
        conn.execute("INSERT INTO users (id, username, is_admin) VALUES (8, 'other', 0)")
        # Uniqueness is per owner now: a second user may have the same setting and set group.
        conn.execute("INSERT INTO settings (key, value, owner_id) VALUES ('theme', 'light', 8)")
        conn.execute("INSERT INTO sets (id, code, name) VALUES ('S1', 'tst', 'Test Set')")
        conn.execute(
            "INSERT INTO collection_groups (name, set_code, owner_id) VALUES ('T', 'tst', 7)"
        )
        conn.execute(
            "INSERT INTO collection_groups (name, set_code, owner_id) VALUES ('T', 'tst', 8)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO collection_groups (name, set_code, owner_id) VALUES ('T', 'tst', 8)"
            )
