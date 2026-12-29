"""Database access: one SQLAlchemy engine for the whole app.

* ``init_app`` builds the engine from ``Settings.database_url`` and closes the
  request-scoped session in ``teardown_appcontext``.
* ``get_session()`` is the request-scoped SQLAlchemy ``Session``;
  ``unit_of_work()`` commits on success and rolls back on error.
* ``get_raw_connection()`` gives the old ``sqlite3``-style code a DB-API
  connection from the *same* engine. Inside a request that already opened a
  session, it hands out that session's connection (``close()`` is a no-op), so
  old and new code share one connection and never fight over SQLite's lock.
* Every SQLite connection sets ``foreign_keys=ON`` and ``journal_mode=WAL``.

This is the only module that opens SQLite connections.
"""

import logging
from collections.abc import Callable
from contextlib import contextmanager
from typing import Any

from flask import g, has_app_context
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_engines: dict[str, Engine] = {}


def make_engine(database_url: str) -> Engine:
    """Engine with the SQLite pragmas applied to every new connection.

    ``NullPool``: a connection lives from checkout to ``close()``, like the
    ``sqlite3.connect`` calls it replaces, so files can be copied or deleted
    between requests (tests, backups) without a lingering handle.
    """
    # insertmanyvalues off: schema.py declares integer primary keys nullable (as SQLite
    # reflects them), which SQLAlchemy refuses to use as a batch-insert sentinel.
    engine = create_engine(
        database_url, poolclass=NullPool, future=True, use_insertmanyvalues=False
    )

    @event.listens_for(engine, "connect")
    def _set_pragmas(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
        finally:
            cursor.close()

    return engine


def engine_for(database_url: str) -> Engine:
    """Cached engine for a URL (scripts and the CLI, which have no Flask app)."""
    if database_url not in _engines:
        _engines[database_url] = make_engine(database_url)
    return _engines[database_url]


def configure(settings) -> Engine:
    """Point this module at the configured database (the CLI has no Flask app)."""
    global _engine
    _engine = engine_for(settings.database_url)
    return _engine


def init_app(app, settings) -> Engine:
    """Create the app's engine and register the request-scoped session cleanup."""
    engine = configure(settings)
    app.extensions["db_engine"] = engine
    app.teardown_appcontext(_close_session)
    return engine


def get_engine() -> Engine:
    if _engine is None:
        raise RuntimeError("database not configured: call create_app() first")
    return _engine


def _new_session() -> Session:
    return Session(bind=get_engine(), expire_on_commit=False)


def get_session() -> Session:
    """The session for the current app context (closed automatically at its end)."""
    if not has_app_context():
        raise RuntimeError("get_session() needs an app context; use unit_of_work() elsewhere")
    if "db_session" not in g:
        g.db_session = _new_session()
    return g.db_session


def _close_session(_exc=None):
    session = g.pop("db_session", None)
    if session is not None:
        session.close()


@contextmanager
def unit_of_work():
    """Commit when the block succeeds, roll back when it raises.

    Inside an app context it uses the request session; elsewhere it opens a
    session of its own and closes it afterwards.
    """
    owns = not has_app_context()
    session = _new_session() if owns else get_session()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        if owns:
            session.close()


class RawConnection:
    """DB-API connection for legacy code.

    Delegates everything to the underlying ``sqlite3`` connection (so
    ``row_factory``, ``cursor()``, ``commit()`` and ``with conn:`` behave as
    before). ``close()`` releases the connection only when this wrapper opened
    it; a connection borrowed from the request session stays open.
    """

    __slots__ = ("_conn", "_release")

    def __init__(self, conn: Any, release: Callable[[], None] | None) -> None:
        object.__setattr__(self, "_conn", conn)
        object.__setattr__(self, "_release", release)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._conn, name, value)

    def __enter__(self) -> "RawConnection":
        self._conn.__enter__()
        return self

    def __exit__(self, *exc: object) -> Any:
        return self._conn.__exit__(*exc)

    def close(self) -> None:
        """Release the connection when this wrapper opened it."""
        if self._release is not None:
            release = self._release
            object.__setattr__(self, "_release", None)
            release()


def raw_connection(engine: Engine | None = None) -> RawConnection:
    """Open a DB-API connection from ``engine`` (default: the app's engine)."""
    pooled = (engine or get_engine()).raw_connection()
    conn = pooled.dbapi_connection
    assert conn is not None  # noqa: S101 - a freshly checked-out connection is never None
    conn.row_factory = None
    return RawConnection(conn, pooled.close)


def get_raw_connection() -> RawConnection:
    if has_app_context() and "db_session" in g and g.db_session.in_transaction():
        conn = g.db_session.connection().connection.dbapi_connection
        return RawConnection(conn, None)
    return raw_connection()


def schema_revision(engine: Engine) -> str | None:
    """Alembic revision stored in the database, or None if it has none."""
    if "alembic_version" not in inspect(engine).get_table_names():
        return None
    with engine.connect() as conn:
        return conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
