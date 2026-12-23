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


def test_migrate_historical_authorize_fairness(monkeypatch, tmp_path):
    import sqlite3

    from backend import coverage, ingest, jobs

    monkeypatch.setattr(coverage, "verify", lambda _: db.SHA)
    with db.db(True) as c:
        for a in entries(132):
            ingest.ingest(c, PLAYER, a["pgn"], archive=a)
        c.execute("update games set notes='kept',reviewed=1 where id=1")
        jobs.enqueue(c, db.game(c, 1), db.Settings(), sha=db.SHA)
        jobs.control(c, 1, "pause")
        c.execute(
            "update jobs set config=json_remove(config,'$.policy','$.schema','$.tables','$.classifier')"
        )
    old = tmp_path / "old"
    old.mkdir()
    c = sqlite3.connect(old / "study.sqlite")
    c.execute("create table migrations(version text primary key, applied real)")
    for filename in ("001.sql", "002.sql"):
        c.executescript((db.ROOT / "backend/migrations" / filename).read_text())
        c.execute("insert into migrations values(?,0)", (filename,))
    c.execute("attach database ? as original", (str(tmp_path / "study.sqlite"),))
    for table in ("settings", "games", "jobs", "imports"):
        fields = ",".join(r[1] for r in c.execute("pragma main.table_info(" + table + ")"))
        c.execute(f"insert into main.{table} select {fields} from original.{table}")
    c.commit()
    c.close()
    monkeypatch.setattr(db, "HOME", old)
    db.init()
    db.init()
    coverage.reconcile(3)
    with db.db(True) as c:
        s = db.settings(c)
        s.preset = "Quality"
        assert coverage.overview(c, s)["historical"] == 131
        assert db.game(c, 1)["notes"] == "kept" and db.game(c, 1)["reviewed"]
        assert c.execute("select status from jobs").fetchall()[0][0] == "paused"
        assert not jobs.claim(c)
        jobs.exclude(c, db.game(c, 2))
        assert len(coverage.authorize(c, s)) == 130
        assert not coverage.authorize(c, s)
    coverage.reconcile()
    with db.db(True) as c:
        assert coverage.overview(c, s)["authorized"] == 2
        jobs.recover(c)
    coverage.reconcile()
    with db.db(True) as c:
        counts = coverage.overview(c, s)
        assert counts["queued"] == 130 and counts["excluded"] == counts["paused"] == 1
        assert (
            c.execute(
                "select count(*) from jobs where json_extract(config,'$.nodes')=10000000"
            ).fetchone()[0]
            == 130
        )
        c.execute("update jobs set priority=50 where id>2")
        for _ in range(7):
            assert jobs.claim(c)["priority"] == 50
        assert jobs.claim(c)["id"] == 2
        assert not c.execute("pragma foreign_key_check").fetchall()
        assert c.execute("pragma integrity_check").fetchone()[0] == "ok"


def test_catchup_restart_and_rollover():
    import threading

    months = ["2025/11", "2025/12", "2026/01", "2026/02"]
    stop = threading.Event()
    stop.set()
    with feed([], months) as client, pytest.raises(InterruptedError):
        sync.sync(db.Settings(), client, history=True, stop=stop)
    with db.db() as c:
        assert c.execute("select count(*) from catchup").fetchone()[0] == 4
    with feed([], months) as client:
        sync.sync(db.Settings(), client)
    with db.db() as c:
        assert c.execute("select count(*) from catchup").fetchone()[0] == 0
        assert (
            c.execute("select count(*) from cache where url glob '*/games/20??/??'").fetchone()[0] == 4
        )


def test_revision_pause_and_owner(monkeypatch):
    from backend import coverage, ingest, jobs

    monkeypatch.setattr(coverage, "verify", lambda _: db.SHA)
    a = entries(1)[0]
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, a["pgn"], archive=a)
    coverage.reconcile()
    with db.db(True) as c:
        jobs.control(c, 1, "cancel")
        a["pgn"] = a["pgn"].replace("Nc6", "d6")
        ingest.ingest(c, PLAYER, a["pgn"], archive=a)
        assert coverage.overview(c, db.settings(c))["excluded"] == 1
        jobs.enqueue(c, db.game(c, 1), db.Settings(), sha=db.SHA)
        c.execute("update settings set value=?", (db.Settings(username="other").model_dump_json(),))
        assert not jobs.claim(c)
        assert not coverage.overview(c, db.settings(c))["backlogPlies"]
