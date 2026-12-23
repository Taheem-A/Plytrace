"""One deliberate, bounded live smoke. Never used in the test suite."""

import datetime
import os
import tempfile
from pathlib import Path

import httpx

from backend import db, sync

with tempfile.TemporaryDirectory() as tmp:
    db.HOME = Path(os.getenv("PLYTRACE_SMOKE", tmp))
    db.init()
    s = db.Settings(auto=False)

    def log(r):
        print(datetime.datetime.now(datetime.UTC), r.status_code, r.url, r.headers.get("cache-control"))

    with httpx.Client(
        headers={"User-Agent": f"{s.agent} ({s.owner})"}, event_hooks={"response": [log]}, timeout=20
    ) as client:
        try:
            print("Imported", sync.sync(s, client))
        except ValueError as exc:
            print(exc)
    with db.db() as c:
        print(sync.status(c, s))
        print(db.rows(c, "select pool,count(*) n from games group by pool"))
