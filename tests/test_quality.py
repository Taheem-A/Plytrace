import threading
import time

import chess
import pytest

from backend import db, engine, ingest, jobs, policy, reports, training, uci
from tests.fixtures import FOOL, PLAYER
from tests.test_engine import Lines, real


@pytest.mark.parametrize(
    ("profile", "limits"), [("Quality", [10, 30, 50]), ("Exhaustive", [30, 50, 100])]
)
@pytest.mark.parametrize("loss", [0.02, 0.05, 0.1, 0.2, 0.45])
def test_matched_escalation(profile, limits, loss):
    s = db.Settings(preset=profile)
    b = chess.Board()
    b.push_san("e4")
    e = Lines(0.5 - loss)
    r = engine.compare(e, b, "e7e5", s.nodes, policy.policy(s))
    pairs = limits if loss >= 0.2 else limits[:2]
    assert [p["limit"] for p in r["searches"]] == [k * 1000000 for k in pairs]
    assert all(x[0] == b.fen() for x in e.calls)
    for i, n in enumerate(pairs):
        assert e.calls[2 * i][1:3] == (n * 1000000, None)
        assert e.calls[2 * i + 1][1:3] == (n * 1000000, b.parse_san("e5"))
    assert e.calls[-1][1] == (10000000 if profile == "Quality" else 20000000)
    assert r["loss"] == loss


def test_caps_stability_and_stall():
    for args in [
        {"custom": 9999},
        {"custom": 20000, "customCap": 19999},
        {"customCap": 100000001},
        {"timeCap": -1},
    ]:
        with pytest.raises(ValueError):
            db.Settings(**args)
    s = db.Settings(preset="Custom", custom=10000, customCap=100000000)
    assert policy.policy(s)["cap"] == 100000000
    for age in (46, 61, 121, 780):
        assert uci.reason(0, age, 4, None) is None
    assert uci.reason(0, 200, 121, None) == "stalled"
    assert uci.reason(10, 11, 1, None) == "time cap"
    assert uci.reason(10, 11, 1, "paused") == "paused"
    for why in ("unequal effective work", "iteration changed", "time cap", "under target"):

        class Suspect(Lines):
            def search(self, b, n, move=None, count=1, why=why):
                r = super().search(b, n, move, count)
                r[0].update(nodes=n, stop="target")
                if why == "unequal effective work" and move:
                    r[0]["nodes"] = n // 3
                if why == "iteration changed":
                    r[0]["previous"] = {"move": "a2a3", "e": 0.5}
                if why == "time cap":
                    r[0]["stop"] = "time cap"
                if why == "under target":
                    r[0]["stop"] = "early"
                return r

        r = engine.compare(Suspect(0.49), chess.Board(), "e2e4", s.nodes, policy.policy(s))
        assert why in r["unresolved"] and r["loss"] is None
        assert len(r["searches"]) == (1 if why == "time cap" else 2)


def test_preferred_reuse_and_reversal():
    s = db.Settings(preset="Quality")
    b = chess.Board()
    e = Lines()
    r = engine.compare(e, b, next(iter(b.legal_moves)).uci(), s.nodes, policy.policy(s), True)
    assert len(r["searches"]) == 2 and all(p["reused"] for p in r["searches"])
    assert all(x[2] is None for x in e.calls)
    for e in (Lines(0.51), Lines(None), Lines(bound=True)):
        r = engine.compare(e, b, "e2e4", s.nodes, policy.policy(s))
        assert len(r["searches"]) == 3 and r["label"] == "Unclassified"


def test_checkpoint_priority_generation_and_restart():
    s = db.Settings()
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, FOOL)
        g = db.game(c, 1)
        j = jobs.enqueue(c, g, s, sha=db.SHA)
        claim = jobs.claim(c)
    w = jobs.Worker()
    fake = Lines()
    runner = jobs.Phases(w, fake, claim, g, 0)
    b = chess.Board()
    first = runner.search(b, 300000)
    with db.db(True) as c:
        f = jobs.enqueue(c, g, s, 70, 0, sha=db.SHA)
    with pytest.raises(uci.Interrupted, match="preemption"):
        runner.search(b, 300000, b.parse_san("e4"))
    with db.db(True) as c:
        jobs.recover(c)
        assert jobs.claim(c)["id"] == f
        jobs.control(c, f, "cancel")
        jobs.control(c, j, "pause")
        jobs.control(c, j, "resume")
        nxt = jobs.claim(c)
        assert not jobs.valid(c, claim)
    runner = jobs.Phases(w, fake, nxt, g, 0)
    assert runner.search(b, 300000) == first and len(fake.calls) == 1
    assert runner.search(b, 300000, b.parse_san("e4"))
    assert len(fake.calls) == 2


@real
def test_native_quality_pair_and_cancel():
    s = db.Settings(preset="Quality", threads=min(4, db.CPU), hash=min(256, db.MEM))
    e = engine.Engine(s)
    try:
        b = chess.Board()
        r = engine.compare(e, b, "a2a3", s.nodes, policy.policy(s))
        pair = r["searches"][0]
        assert not pair["reused"]
        for line in [pair["best"], pair["played"]]:
            assert line["actualNodes"] >= 10000000 and line["depth"] and line["elapsed"] > 0
            assert engine.evidence(b, [chess.Move.from_uci(u) for u in line["pv"]])[0] == line["san"]
        assert r["work"]["nodes"] >= 20000000
        print(
            "Native pair",
            [(v["limit"], v["best"]["actualNodes"], v["played"]["actualNodes"]) for v in r["searches"]],
            r["work"],
        )
        stop = threading.Event()
        e.progress = lambda info: stop.set()
        e.interrupt = lambda: "canceled" if stop.is_set() else None
        then = time.monotonic()
        with pytest.raises(uci.Interrupted, match="canceled"):
            e.search(b, 100000000)
        assert time.monotonic() - then < 8
        e.interrupt = e.progress = None
        assert e.search(b, 100000)[0]["stop"] == "target"
    finally:
        e.close()


@real
def test_atomic_upgrade():
    s = db.Settings(preset="Preview", threads=1, hash=32)
    w = jobs.Worker()

    def finish(jid):
        for _ in range(4):
            with db.db(True) as c:
                j = jobs.claim(c)
            assert j["id"] == jid
            w.step(j)

    try:
        with db.db(True) as c:
            ingest.ingest(c, PLAYER, FOOL)
            old = jobs.enqueue(c, db.game(c, 1), s)
        finish(old)
        with db.db(True) as c:
            g = db.game(c, 1)
            ex = training.due(c)[0]
            q, _ = training.puzzle(c, ex["id"])
            due = training.record(c, q, None, True)["due"]
            s.preset = "Standard"
            new = jobs.enqueue(c, g, s)
            jobs.control(c, new, "cancel")
            assert db.game(c, 1)["active"] == old
            jobs.control(c, new, "retry")
            c.execute("update jobs set status='failed' where id=?", (new,))
            assert reports.detail(c, db.game(c, 1))["done"] == 4
            jobs.control(c, new, "retry")
        finish(new)
        with db.db(True) as c:
            assert db.game(c, 1)["active"] == new
            assert c.execute("select due from puzzles where id=?", (ex["id"],)).fetchone()[0] == due
            jobs.activate(c, db.game(c, 1), old)
            assert db.game(c, 1)["active"] == old and len(training.due(c))
            assert c.execute("select count(*) from attempts").fetchone()[0] == 1
    finally:
        w.close()


def test_shared_interactive_requests():
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, FOOL)
        g = db.game(c, 1)
        s = db.Settings(preset="Preview")

        def explore(token):
            return jobs.enqueue(c, g, s, 70, 0, sha=db.SHA, branch=["e2e4"], token=token)

        a = explore("a")
        assert explore("b") == a
        jobs.release(c, a, "a")
        assert jobs.claim(c)["id"] == a
        jobs.release(c, a, "b")
        assert db.one(c, "select status from jobs")["status"] == "canceled"
        assert explore(None) == a and explore("c") == a
        jobs.release(c, a, "c")
        jobs.recover(c)
        assert jobs.claim(c)["id"] == a


def test_semantic_identity():
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, FOOL)
        g = db.game(c, 1)
        s = db.Settings()
        same = jobs.enqueue(c, g, s, sha=db.SHA)
        s.custom = 500000
        assert jobs.enqueue(c, g, s, sha=db.SHA) == same
        s.preset = "Quality"
        high = jobs.enqueue(c, g, s, sha=db.SHA)
        assert high != same
        s.timeCap = 1
        timed = jobs.enqueue(c, g, s, sha=db.SHA)
        table = jobs.enqueue(c, g, s, sha=db.SHA, table={"sha": "trusted fixture"})
        assert len({high, timed, table}) == 3
        assert jobs.enqueue(c, g, s, sha=db.SHA, table={"sha": "trusted fixture"}) == table
        assert jobs.enqueue(c, g, s, target=0, sha=db.SHA) != timed
