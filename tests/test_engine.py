import concurrent.futures
import io
import time

import chess
import chess.engine
import chess.pgn
import psutil
import pytest

from backend import db, engine, ingest, jobs, reports, training

from .fixtures import FOOL, PLAYER, archive


@pytest.mark.parametrize(
    "v,name",
    [
        (0, "Close"),
        (0.02, "Close"),
        (0.02001, "Playable"),
        (0.05, "Playable"),
        (0.05001, "Slip"),
        (0.12, "Slip"),
        (0.12001, "Error"),
        (0.25, "Error"),
        (0.25001, "Critical"),
    ],
)
def test_thresholds(v, name):
    assert engine.label(v) == name


def test_pov_and_terminal():
    assert engine.expectation([50, 50, 0]) == 0.75
    assert engine.expectation([500, 500, 0]) == 0.75
    assert engine.expectation([0, 0, 0]) is None
    b = chess.Board()
    b.push_san("e4")
    for score in [chess.engine.Cp(50), chess.engine.Mate(2), chess.engine.Mate(-3)]:
        data = engine.line(
            b, {"pv": [b.parse_san("e5")], "score": chess.engine.PovScore(score, chess.BLACK)}, 1000
        )
        if score.is_mate():
            assert data["whiteMate"] == -score.mate() and data["cp"] is None
        else:
            assert data["whiteCP"] == -50 and data["e"] is None
    b = chess.Board("7k/5K2/8/6Q1/8/8/8/8 w - - 0 1")
    assert (
        engine.line(
            b,
            {
                "pv": [b.parse_san("Qg6")],
                "score": chess.engine.PovScore(chess.engine.Cp(300), chess.WHITE),
            },
            10,
        )["e"]
        == 0.5
    )
    with pytest.raises(ValueError):
        engine.evidence(b, [chess.Move.from_uci("a2a4")])


class Lines:
    def __init__(self, played=0.4, bound=False, mate=None):
        self.played, self.bound, self.mate = played, bound, mate
        self.calls = []

    def search(self, b, n, move=None, count=1):
        self.calls.append((b.fen(), n, move, count))
        return [
            {
                "e": self.played if move else 0.5,
                "cp": 0,
                "mate": None if move else self.mate,
                "pv": [(move or next(iter(b.legal_moves))).uci()],
                "bound": self.bound,
            }
        ]


def test_compare():
    b = chess.Board()
    for score, bound, expected in [
        (0.51, False, None),
        (0.501, False, 0),
        (0.2, True, None),
        (None, False, None),
        (0.45, False, 0.05),
    ]:
        e = Lines(score, bound)
        r = engine.compare(e, b, "e2e4", 100000)
        assert r["loss"] == expected
        if expected != 0:
            assert r["refined"] and e.calls[0][:2] == e.calls[1][:2] and e.calls[2][:2] == e.calls[3][:2]
    e = Lines(mate=3)
    assert engine.compare(e, b, "e2e4", 100000)["tags"] == ["Lost forced mate"]
    assert engine.compare(e, b, next(iter(b.legal_moves)).uci(), 100000)["label"] == "Preferred"
    forced = chess.Board("7k/8/6K1/8/8/8/8/7R b - - 0 1")
    assert forced.legal_moves.count() == 1
    assert engine.compare(e, forced, "h8g8", 100000)["label"] == "Forced"


def test_weights_schedule_and_alternatives():
    def score(loss):
        return {"label": "Slip", "loss": loss, "cpLoss": 10, "played": {"mate": None}}

    assert (
        reports.summary([score(0.1), score(0.1), score(0.04), {"label": "Forced", "loss": 0}], 5)[
            "quality"
        ]
        == 92
    )
    assert training.grade("Find a strong move", score(0.02))
    assert not training.grade("Find a strong move", score(0.021))
    assert training.grade("Find a strong move", score(None)) is None
    assert not training.grade("Find the forced mate", score(0))
    assert reports.summary([], 0)["quality"] is None


def test_no_engine(tmp_path):
    for path in ("relative.exe", str(tmp_path / "no.exe"), str(tmp_path / "../bad.exe")):
        with pytest.raises(ValueError):
            engine.verify(path)
    fake = tmp_path / "test.exe"
    fake.write_bytes(b"untrusted")
    with pytest.raises(ValueError):
        engine.verify(str(fake))


real = pytest.mark.skipif(
    not db.ENGINE.is_file(), reason="install verified Windows Stockfish with setup.ps1"
)


@real
def test_concurrent_claim_control_stale():
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, archive()["pgn"], archive=archive())

    def submit(_):
        with db.db(True) as c:
            return jobs.enqueue(c, db.game(c, 1), db.Settings())

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(submit, range(4)))) == 1
    with db.db(True) as c:
        assert jobs.claim(c)["id"] == 1 and jobs.claim(c) is None
        jobs.recover(c)
        for op, state in [
            ("pause", "paused"),
            ("resume", "queued"),
            ("cancel", "canceled"),
            ("retry", "queued"),
        ]:
            jobs.control(c, 1, op)
            assert db.one(c, "select status from jobs")["status"] == state
        a = archive()
        a["pgn"] = a["pgn"].replace("Nc6", "d6")
        ingest.ingest(c, PLAYER, a["pgn"], archive=a)
        assert db.one(c, "select status from jobs")["status"] == "stale"
        assert c.execute("select count(*) from imports").fetchone()[0] == 2


@real
def test_stockfish_kill_restart_and_training():
    s = db.Settings(threads=1, hash=32, preset="Preview", sync=False)
    with db.db(True) as c:
        c.execute("update settings set value=?", (s.model_dump_json(),))
        ingest.ingest(c, PLAYER, FOOL)
        jobs.enqueue(c, db.game(c, 1), s)
    w = jobs.Worker()
    w.thread.start()
    try:
        end = time.monotonic() + 30

        def until(test):
            while time.monotonic() < end:
                with db.db() as c:
                    j = db.one(c, "select * from jobs")
                if test(j):
                    return j
                time.sleep(0.01)
            raise AssertionError(j)

        until(lambda j: w.engine is not None and j["status"] == "running")
        pid = w.engine.proc.transport.get_pid()
        psutil.Process(pid).kill()
        until(lambda j: j["status"] == "completed")
        second = w.engine.proc.transport.get_pid()
        assert second != pid
    finally:
        w.shutdown()
    assert not psutil.pid_exists(second)
    with db.db(True) as c:
        g = db.game(c, 1)
        d = reports.detail(c, g.copy())
        assert d["done"] == 4 and len(d["scores"]) == 4 and d["config"]["engine"]["sha"] == db.SHA
        for i, r in d["scores"].items():
            b = engine.root(g, i)
            for l in [r["best"], r["played"], *r["alternatives"]]:
                assert l["san"] == engine.evidence(b, [chess.Move.from_uci(u) for u in l["pv"]])[0]
                assert l["nodes"] > 0 and l["wdl"]
        assert d["scores"][2]["played"]["mate"] == -1
        assert "Allowed forced mate" in d["scores"][2]["tags"]
        assert d["scores"][3]["best"]["whiteMate"] == -1
        pg = chess.pgn.read_game(io.StringIO(reports.annotated(c, g.copy())))
        assert not pg.errors and pg.end().board().is_checkmate()
        assert jobs.enqueue(c, g, s) == 1 and not jobs.claim(c)
        ex = training.due(c)[0]
        q, b = training.puzzle(c, ex["id"])
        assert b.fen() == d["plies"][2]["pre"]
        assert not training.record(c, q, None, True)["accepted"]
        for stage, days in enumerate([1, 3, 7, 14, 30, 30]):
            q, b = training.puzzle(c, ex["id"])
            r = db.load(q["data"])
            r.update(played=r["best"], loss=0)
            out = training.record(c, q, r["best"]["pv"][0], False, r)
            assert abs(out["due"] - db.now() - days * 86400) < 2
        assert c.execute("select count(*) from attempts").fetchone()[0] == 7
