"""Copy every row from a local PrepTrack SQLite file into a (fresh) Turso database.

    TURSO_DATABASE_URL=libsql://... TURSO_AUTH_TOKEN=... python scripts/copy_to_turso.py backup.db

Creates the schema if needed and keeps every id, so tokens, attempts and story themes stay linked.
Refuses to run if the target already has users, so it can't create duplicates.
"""

import os
import sqlite3
import sys
from pathlib import Path

import libsql

SCHEMA = Path(__file__).resolve().parent.parent / "preptrack" / "schema.sql"
# Parents before children, so foreign keys always point at rows that already exist.
TABLES = ["users", "tokens", "problems", "attempts", "stories", "story_themes",
          "applications", "application_events"]


def main(source: str) -> None:
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = libsql.connect(database=os.environ["TURSO_DATABASE_URL"],
                         auth_token=os.environ.get("TURSO_AUTH_TOKEN", ""))
    dst.executescript(SCHEMA.read_text())
    dst.commit()
    if dst.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        sys.exit("Target database already has users; refusing to copy over it.")

    for table in TABLES:
        cur = src.execute(f"SELECT * FROM {table}")
        cols = [d[0] for d in cur.description]
        sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
        rows = cur.fetchall()
        for row in rows:
            dst.execute(sql, tuple(row))
        dst.commit()
        copied = dst.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table:20} {len(rows):6} rows read, {copied:6} in target")
        if copied != len(rows):
            sys.exit(f"Row count mismatch in {table}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
