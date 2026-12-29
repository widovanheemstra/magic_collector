"""Engine, session, unit of work and legacy connections (ticket 12)."""

import re
import sqlite3
from pathlib import Path

import pytest
from conftest import _APP, DATABASE
from sqlalchemy import text

from magic_collector import db

ROOT = Path(__file__).resolve().parents[1]


def _setting(key):
    conn = sqlite3.connect(DATABASE)
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def test_connections_enforce_foreign_keys_and_use_wal():
    with db.get_engine().connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"


def test_unit_of_work_commits_on_success():
    with _APP.app_context(), db.unit_of_work() as session:
        session.execute(
            text("INSERT INTO settings (key, value, owner_id) VALUES ('uow', 'yes', 1)")
        )
    assert _setting("uow") == "yes"


def test_unit_of_work_rolls_back_on_error():
    with _APP.app_context(), pytest.raises(RuntimeError), db.unit_of_work() as session:
        session.execute(text("INSERT INTO settings (key, value, owner_id) VALUES ('uow', 'no', 1)"))
        raise RuntimeError("boom")
    assert _setting("uow") is None


def test_unit_of_work_works_outside_an_app_context():
    with db.unit_of_work() as session:
        session.execute(
            text("INSERT INTO settings (key, value, owner_id) VALUES ('uow', 'ctx', 1)")
        )
    assert _setting("uow") == "ctx"


def test_raw_connection_row_factory_does_not_leak_between_connections():
    first = db.get_raw_connection()
    first.row_factory = sqlite3.Row
    first.close()
    second = db.get_raw_connection()
    try:
        assert second.execute("SELECT 1 AS one").fetchone() == (1,)
    finally:
        second.close()


def test_legacy_code_shares_the_request_session_connection():
    """Inside a request that opened a session, legacy helpers use its connection
    (one writer, no lock fight) and closing it does not end the session's."""
    with _APP.app_context():
        session = db.get_session()
        session.execute(
            text("INSERT INTO settings (key, value, owner_id) VALUES ('shared', '1', 1)")
        )
        raw = db.get_raw_connection()
        assert raw.execute("SELECT value FROM settings WHERE key = 'shared'").fetchone() == ("1",)
        raw.close()
        assert session.execute(text("SELECT 1")).scalar() == 1  # still usable
        session.rollback()
    assert _setting("shared") is None


def test_session_is_closed_when_the_app_context_ends():
    with _APP.app_context():
        session = db.get_session()
        session.execute(text("SELECT 1"))
        assert session.in_transaction()
    assert not session.in_transaction()


def test_only_db_module_opens_sqlite_connections():
    offenders = []
    for folder in ("src", "scripts"):
        for path in (ROOT / folder).rglob("*.py"):
            if path.name in (
                "db.py",
                "smoke_scryfall_api.py",
            ):  # smoke_scryfall_api.py: standalone smoke script
                continue
            if re.search(r"sqlite3\.connect\(", path.read_text(encoding="utf-8")):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
