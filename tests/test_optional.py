import sys
from pathlib import Path

import chess
import chess.engine
import pytest

from backend import app, db, engine, ingest, jobs, lc0, resources, uci
from tests.fixtures import FOOL, PLAYER


def test_local_manifests(tmp_path, monkeypatch):
    assert resources.tables("")["state"] == "disabled"
    assert resources.tables("../tables")["state"] == "unavailable"
    assert resources.tables(str(tmp_path))["state"] == "missing"
    f = tmp_path / "KQvK.rtbw"
    f.write_bytes(b"bad")
    assert resources.tables(str(tmp_path))["state"] == "unavailable"
    f.write_bytes(chess.Board.tbw_magic + bytes(76))
    info = resources.tables(str(tmp_path))
    assert info["state"] == "untrusted" and info["dtz"] == 0
    monkeypatch.setenv("PLYTRACE_SYZYGY_SHA256", info["sha"])
    assert resources.tables(str(tmp_path))["pieces"] == 3
    f.write_bytes(chess.Board.tbw_magic + bytes(140))
    assert resources.tables(str(tmp_path))["state"] == "untrusted"


class Tables:
    def probe_wdl(self, b):
        return 2 if b.turn else -2

    def probe_dtz(self, b):
        return 3 if b.turn else -2


def test_rule_context():
    b = chess.Board("7k/5K2/8/6Q1/8/8/8/8 w - - 0 1")
    r = resources.confirm(Tables(), b, ["g5g6", "g5g7", "g5g4"])
    assert r["successors"]["g5g6"]["moverWdl"] == 0
    assert r["successors"]["g5g7"]["terminal"] == "CHECKMATE"
    assert r["successors"]["g5g4"]["moverWdl"] == 2
    for val, expected in [(1, "cursed win"), (-1, "blessed loss")]:
        tb = Tables()
        tb.probe_wdl = lambda _, v=val: v
        tb.probe_dtz = lambda _, v=val: v * 103
        assert resources.probe(tb, b)["rule"] == expected
    b.halfmove_clock = 95
    for root in (b, chess.Board()):
        with pytest.raises(ValueError):
            resources.confirm(Tables(), root, [])
    b.halfmove_clock = 0
    tb = Tables()

    def missing(_):
        raise KeyError("missing DTZ")

    tb.probe_dtz = missing
    with pytest.raises(KeyError):
        resources.confirm(tb, b, ["g5g6"])
    for u in ["g5g4", "h8h7", "g4g5", "h7h8"]:
        b.push_uci(u)
    assert b.is_repetition(2)
    with pytest.raises(ValueError):
        resources.probe(Tables(), b)


@pytest.fixture
def neural(tmp_path, monkeypatch):
    exe = tmp_path / "fixture.exe"
    net = tmp_path / "network.pb"
    s = db.Settings(lc0=str(exe), weights=str(net), backend="blas")
    assert resources.neural(s)["state"] == "missing executable"
    exe.write_bytes(b"fixture")
    assert resources.neural(s)["state"] == "untrusted binary"
    monkeypatch.setenv("PLYTRACE_LC0_SHA256", engine.fingerprint(exe))
    assert resources.neural(s)["state"] == "missing weights"
    net.write_bytes(b"fixture network")
    assert resources.neural(s)["state"] == "untrusted network"
    monkeypatch.setenv("PLYTRACE_WEIGHTS_SHA256", engine.fingerprint(net))
    original = chess.engine.SimpleEngine.popen_uci

    def launch(args, timeout):
        assert args == [s.lc0]
        return original(
            [sys.executable, "-u", str(Path(__file__).with_name("uci_fixture.py"))], timeout=timeout
        )

    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", launch)
    return s


def test_neural_protocol(neural):
    s = neural
    pin = resources.neural(s)
    e = lc0.Adapter(s, pin)
    try:
        assert e.meta["state"] == "CPU fallback" and not e.meta["gpuVerified"]
        assert e.meta["choices"] == ["blas", "fixture_gpu"]
        r = lc0.compare(
            e, chess.Board(), "e2e4", 5000, {"best": {"pv": ["e2e4"]}, "played": {}, "loss": 0}
        )
        assert r["nativeLoss"] == 0.5 and len(r["notes"]) == 2
        assert r["restricted"]["san"] == ["e4"] and r["preferred"]["visits"] == 5000
        e.interrupt = lambda: "canceled"
        with pytest.raises(uci.Interrupted):
            e.search(chess.Board(), 9999)
    finally:
        e.close()
    s.backend = "invalid"
    with pytest.raises(ValueError, match="Incompatible backend"):
        lc0.Adapter(s, resources.neural(s))
    s.backend = "fixture_gpu"
    e = lc0.Adapter(s, resources.neural(s))
    assert not e.meta["gpuVerified"]
    e.close()
    Path(s.weights).write_bytes(b"changed network")
    with pytest.raises(ValueError):
        lc0.Adapter(s, pin)


@pytest.mark.parametrize("branch", [[], ["e2e4"]])
def test_isolated_verification(neural, branch):
    s = neural
    with db.db(True) as c:
        c.execute("update settings set value=?", (s.model_dump_json(),))
        ingest.ingest(c, PLAYER, FOOL)
        g = db.game(c, 1)
        jid = jobs.enqueue(c, g, s, sha=db.SHA, target=0 if branch else None, branch=branch)
        p = db.load(g["plies"])[0]
        data = db.dump({"best": {"pv": ["e2e4"]}, "played": {"pv": branch or [p["uci"]]}, "loss": 0})
        db.insert(c, "results", job=jid, ply=0, history=p["history"], data=data)
        c.execute("update jobs set status='paused' where id=?", (jid,))
        active = db.game(c, 1)["active"]
    request = app.Neural(primary=jid, anchor=0, moves=branch)
    with pytest.raises(ValueError):
        app.neural(1, app.Neural(primary=jid, anchor=0, moves=["d2d4"]))
    secondary = app.neural(1, request)
    assert secondary != jid and secondary == app.neural(1, request)
    with db.db(True) as c:
        jobs.control(c, secondary, "cancel")
        jobs.control(c, secondary, "retry")
        j = jobs.claim(c)
    jobs.Worker().step(j)
    assert app.verification(secondary)["data"]["nativeLoss"] == 0.5
    with db.db() as c:
        assert db.game(c, 1)["active"] == active
        assert c.execute("select data from results where job=?", (jid,)).fetchone()[0] == data
        assert not c.execute("select * from puzzles").fetchall()


def test_process_specific_gpu_and_unsupported():
    from backend import gpu

    assert (
        gpu.active(
            [("pid_31_engtype_Compute", 1), ("pid_3_engtype_Copy", 2), ("pid_3_engtype_Compute", 0)], 3
        )
        == []
    )
    assert gpu.active([("pid_3_engtype_Compute_0", 0.1)], 3)
    assert resources.neural(db.Settings())["state"] == "disabled"

    class Partial:
        def search(self, b, nodes, move=None):
            if move:
                return [{"unsupported": True}]
            return [{"pv": ["e2e4"], "e": None}]

    for move, why in [("a2a3", "Restricted"), ("e2e4", "Native WDL")]:
        r = lc0.compare(Partial(), chess.Board(), move, 5000, {"best": {"pv": ["e2e4"]}})
        assert why in r["limitation"] and r["nativeLoss"] is None


def test_stalled_child_ignoring_stop(neural, monkeypatch):
    e = lc0.Adapter(neural, resources.neural(neural))
    monkeypatch.setattr(uci, "reason", lambda *_: "stalled")
    try:
        with pytest.raises(TimeoutError, match="No UCI node progress"):
            e.search(chess.Board(), 8888)
        assert e.proc.returncode.result(timeout=5) is not None
    finally:
        e.close()
