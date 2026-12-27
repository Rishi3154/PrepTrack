"""Database access.

Locally and in tests PrepTrack uses a SQLite file via the standard library. When
`TURSO_DATABASE_URL` is set (e.g. on Vercel, which has no persistent disk), it connects to a
hosted Turso/libSQL database instead. libSQL speaks the same SQL dialect, so the routes don't
change; `_LibsqlConnection` below only papers over the small API differences.
"""

import sqlite3
from pathlib import Path

from flask import Flask, current_app, g

SCHEMA = Path(__file__).with_name("schema.sql")


class _Row:
    """Read-only row that, like sqlite3.Row, supports row[0], row["col"] and dict(row)."""

    __slots__ = ("_names", "_values")

    def __init__(self, names: tuple[str, ...], values: tuple):
        self._names = names
        self._values = values

    def keys(self) -> list[str]:
        return list(self._names)

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._values[self._names.index(key)]
        return self._values[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


class _LibsqlCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        # Hosted Turso can return some column names upper-cased (e.g. "ACTION", an SQL keyword).
        # Every PrepTrack column is lower-case, so normalise to match sqlite3.
        self._names = tuple(d[0].lower() for d in cursor.description or ())
        # libsql reads these from the connection, so a later statement would change them.
        # sqlite3 fixes them per cursor; capture them now to match.
        self.lastrowid = cursor.lastrowid
        self.rowcount = cursor.rowcount

    def _wrap(self, values):
        return None if values is None else _Row(self._names, tuple(values))

    def fetchone(self):
        return self._wrap(self._cursor.fetchone())

    def fetchall(self):
        return [self._wrap(v) for v in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


def _translate_errors(fn, *args):
    try:
        return fn(*args)
    except ValueError as exc:
        # libsql reports constraint violations as ValueError; the app expects sqlite3's type.
        if "constraint failed" in str(exc):
            raise sqlite3.IntegrityError(str(exc)) from exc
        raise


class _LibsqlConnection:
    """Wraps a libsql connection so it behaves like the sqlite3 connection the app was written for."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql: str, params=()):
        return _LibsqlCursor(_translate_errors(self._conn.execute, sql, tuple(params)))

    def executemany(self, sql: str, seq):
        for params in seq:
            _translate_errors(self._conn.execute, sql, tuple(params))

    def executescript(self, script: str):
        _translate_errors(self._conn.executescript, script)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False


def _connect(config):
    url = config.get("TURSO_DATABASE_URL")
    if url:
        import libsql  # only needed when a hosted database is configured

        conn = libsql.connect(database=url, auth_token=config.get("TURSO_AUTH_TOKEN") or "")
        return _LibsqlConnection(conn)
    conn = sqlite3.connect(config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def get_db():
    if "db" not in g:
        conn = _connect(current_app.config)
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app: Flask) -> None:
    if not app.config.get("TURSO_DATABASE_URL"):
        db_path = app.config["DATABASE"]
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = _connect(app.config)
    try:
        conn.executescript(SCHEMA.read_text())
        conn.commit()
    finally:
        conn.close()
    app.teardown_appcontext(close_db)


def row_to_dict(row) -> dict | None:
    return dict(row) if row is not None else None
