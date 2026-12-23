import chess
import pytest

from backend import db, engine, ingest, jobs, reports, training

from .fixtures import FOOL, PLAYER, archive


def test_bound_preserved():
    prior = {"bound": False, "mate": None, "e": 0.52, "nodes": 305000}
    r = {"bound": True, "mate": None, "e": 0.53, "completedIteration": prior}
    assert engine.completed(r, 300000)["interruptedBound"]["bound"]
    for field, val in (("e", 0.47), ("nodes", 290000), ("mate", 3)):
        changed = {**r, "completedIteration": {**prior, field: val}}
        assert engine.completed(changed, 300000)["bound"]


def test_material_and_fork():
    b = chess.Board("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1")
    moves = ["b5c7", "e8d7", "c7a8"]
    san, facts = engine.evidence(b, [chess.Move.from_uci(u) for u in moves])
    assert san == ["Nc7+", "Kd7", "Nxa8"] and "5 material points" in facts[-1]
    assert engine.checking_fork(b, moves)
    guarded = chess.Board("r3k2r/8/8/1N6/8/8/8/4K3 w - - 0 1")
    assert not engine.checking_fork(guarded, moves)


def test_variations_and_result():
    ingest.parse("1. e4 (1. d4 d5) e5 1-0")
    with pytest.raises(ValueError):
        ingest.parse("1. e4 (1. d4 nonsense) e5 1-0")
    with db.db(True) as c:
        a = archive()
        a["black"]["result"] = "playing"
        with pytest.raises(ValueError):
            ingest.ingest(c, PLAYER, a["pgn"], archive=a)
        with pytest.raises(ValueError):
            ingest.ingest(c, PLAYER, FOOL, archive={"rules": "chess"})
        item = ingest.ingest(c, PLAYER, '[White "leshuriken1"]\n[Termination "timeout"]\n\n1. e4 0-1')
        assert db.game(c, item["id"])["reason"] == "timeout"


def test_checkpoint_crash_before_commit():
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, FOOL)
        j = jobs.enqueue(c, db.game(c, 1), db.Settings(), sha=db.SHA)
        jobs.claim(c)
    with pytest.raises(RuntimeError), db.db(True) as c:
        db.insert(c, "results", job=j, ply=0, history="test", data="{}")
        raise RuntimeError("power loss")
    with db.db(True) as c:
        jobs.recover(c)
        assert (
            jobs.claim(c)["done"] == 0 and c.execute("select count(*) from results").fetchone()[0] == 0
        )
        c.execute("update jobs set config=json_set(config,'$.version','old')")
        jobs.recover(c)
        assert not jobs.claim(c)


def test_puzzle_and_analytics_provenance():
    with db.db(True) as c:
        for k in (1, 2):
            ingest.ingest(c, PLAYER, FOOL.replace("Fixture B", f"Fixture {k}"))
            g = db.game(c, k)
            j = jobs.enqueue(c, g, db.Settings(), sha=db.SHA)
            ps = db.load(g["plies"])
            for i in [0, 2] if k == 1 else [2]:
                r = {
                    "loss": 0.08 if k == 1 else 0.2,
                    "cpLoss": 20,
                    "label": "Slip" if k == 1 else "Error",
                    "version": db.VERSION,
                    "tags": [],
                    "best": {
                        "e": 0.8,
                        "pv": ["e2e4"],
                        "san": ["e4"],
                        "mate": None,
                        "limit": 300000,
                        "bound": False,
                    },
                    "played": {
                        "e": 0.72 if k == 1 else 0.6,
                        "pv": [ps[i]["uci"]],
                        "san": [ps[i]["san"]],
                        "mate": None,
                        "limit": 300000,
                        "bound": False,
                    },
                    "legal": 20,
                    "refined": False,
                }
                db.insert(c, "results", job=j, ply=i, history=ps[i]["history"], data=db.dump(r))
                training.create(c, g, j, i, r)
        assert len(training.due(c)) == 2

        def report():
            return reports.analytics(c, reports.Filters(pool="rapid"))

        stats = report()
        assert stats["stats"]["quality"] == 88 and stats["stats"]["n"] == 3
        assert stats["phase"]["Opening"] == pytest.approx([3, 0.12])
        assert stats["patterns"][0]["n"] == 2
        c.execute("update jobs set config=json_set(config,'$.version','older') where id=2")
        assert report()["stats"]["quality"] == 92


def test_truncate_engine_tail_at_exact_draw():
    # Engine may continue playing king moves beyond an automatic bare-kings draw.
    b = chess.Board("8/8/8/4K3/4p3/8/2k5/8 w - - 0 66")
    info = {
        "pv": [chess.Move.from_uci(m) for m in ("e5e4", "c2c3", "e4d4")],
        "score": chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE),
    }
    result = engine.line(b, info, 300000)
    assert result["pv"] == ["e5e4"] and result["san"] == ["Kxe4"]
    assert result["trimmedAfterTerminal"] == 2 and result["e"] == 0.5
    assert b.fen().endswith("0 66")
