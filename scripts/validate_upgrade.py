"""Compare every original data column on a disposable copy of a standalone online backup."""

import hashlib
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from backend import coverage, db
from scripts.audit import audit


def signature(conn, t, columns):
    h = hashlib.sha256()
    count = 0
    for row in conn.execute(f'SELECT {columns} FROM "{t}" order by rowid'):
        h.update(repr(tuple(row)).encode())
        count += 1
    return count, h.digest()


def main(backup):
    with tempfile.TemporaryDirectory() as tmp:
        db.HOME = Path(tmp)
        dest = db.HOME / "study.sqlite"
        shutil.copyfile(backup, dest)
        c = sqlite3.connect(dest)
        columns = {
            t: ",".join('"' + r[1] + '"' for r in c.execute(f'pragma table_info("{t}")'))
            for (t,) in c.execute(
                "select name from sqlite_master where type='table' and name!='migrations'"
            )
        }
        before = {t: signature(c, t, col) for t, col in columns.items()}
        c.close()
        db.init()
        db.init()
        with db.db() as c:
            assert all(signature(c, t, col) == before[t] for t, col in columns.items())
            print("Preserved", {t: v[0] for t, v in before.items()})
            print("Coverage", coverage.overview(c, db.settings(c)))
        audit()


if __name__ == "__main__":
    main(sys.argv[1])
