from preptrack.db import _LibsqlCursor


class _FakeCursor:
    description = (("ID", None), ("ACTION", None))
    lastrowid = 7
    rowcount = 1

    def fetchone(self):
        return (1, "Fixed it")

    def fetchall(self):
        return [(1, "Fixed it")]


def test_libsql_rows_use_lowercase_column_names():
    # Hosted Turso returns keyword columns such as ACTION upper-cased; the API must still say "action".
    cur = _LibsqlCursor(_FakeCursor())
    row = cur.fetchone()
    assert dict(row) == {"id": 1, "action": "Fixed it"}
    assert row["action"] == row[1] == "Fixed it"
    assert [dict(r) for r in cur.fetchall()] == [{"id": 1, "action": "Fixed it"}]
    assert cur.lastrowid == 7
