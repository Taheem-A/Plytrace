import httpx
import pytest

from backend import db, sync
from tests.fixtures import PLAYER, archive


def feed(records, months=None):
    def handler(req):
        url = str(req.url)
        if url.endswith("/archives"):
            return httpx.Response(
                200,
                json={"archives": [sync.base(PLAYER) + "/games/" + m for m in (months or ["2025/05"])]},
            )
        if "/games/" in url:
            return httpx.Response(200, json={"games": records})
        return httpx.Response(200, json={"username": PLAYER})

    return httpx.Client(transport=httpx.MockTransport(handler))


def entries(n):
    return [
        {**archive(), "url": f"https://www.chess.com/game/live/{20000 + i}", "end_time": 1747569876 + i}
        for i in range(n)
    ]


@pytest.mark.parametrize("n", [0, 1, 10, 12, 112])
def test_all_new_games(n, monkeypatch):
    monkeypatch.setattr("backend.coverage.verify", lambda _: db.SHA)
    s = db.Settings()
    with feed(entries(n)) as client:
        assert sync.sync(s, client) == n
        assert sync.sync(s, client) == 0
    with db.db() as c:
        assert c.execute("select count(*) from games").fetchone()[0] == n
        assert c.execute("select count(*) from jobs where kind='review'").fetchone()[0] == n


def test_missing_engine_auto_switch_and_freeze(monkeypatch):
    from backend import coverage, jobs

    s = db.Settings(auto=False)
    with db.db(True) as c:
        c.execute("update settings set value=?", (s.model_dump_json(),))
    with feed(entries(3)) as client:
        sync.sync(s, client)
    with db.db(True) as c:
        assert coverage.overview(c, s)["waiting"] == 3
        s.auto = True
        c.execute("update settings set value=?", (s.model_dump_json(),))

    def missing(_):
        raise ValueError("missing")

    monkeypatch.setattr(coverage, "verify", missing)
    coverage.reconcile()
    with db.db(True) as c:
        assert coverage.overview(c, s)["blocked"] == 3
        s.preset = "Deep"
        c.execute("update settings set value=?", (s.model_dump_json(),))
    monkeypatch.setattr(coverage, "verify", lambda _: db.SHA)
    coverage.reconcile()
    with db.db(True) as c:
        assert db.load(db.one(c, "select config from jobs")["config"])["nodes"] == 300000
        jobs.control(c, 1, "cancel")
        jobs.control(c, 2, "pause")
        jobs.recover(c)
    coverage.reconcile()
    with db.db() as c:
        counts = coverage.overview(c, s)
        assert counts["canceled"] == counts["paused"] == counts["queued"] == 1


def test_unseen_intermediate_months():
    with feed([]) as client:
        sync.sync(db.Settings(), client)
    with db.db(True) as c:
        c.execute("update cache set next=0")
    months = ["2025/05", "2025/06", "2025/08", "2025/09"]
    with feed([], months) as client:
        sync.sync(db.Settings(), client)
    with db.db() as c:
        assert (
            c.execute("select count(*) from cache where url glob '*/games/20??/??'").fetchone()[0] == 4
        )
        assert not c.execute("select 1 from catchup").fetchone()
