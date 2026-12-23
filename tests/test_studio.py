"""Independent fixtures for second-pass interpretation, interaction and study boundaries."""

import time

import chess
import pytest
from fastapi.testclient import TestClient

from backend import classify as grades
from backend import db, ingest, jobs, reports, study
from backend.app import app
from tests.fixtures import PLAYER, TACTIC


def line(b, moves, e):
    bb = b.copy()
    pv = moves.split()
    san = []
    for u in pv:
        san.append(bb.san(bb.parse_uci(u)))
        bb.push_uci(u)
    return {"pv": pv, "san": san, "e": e, "bound": False, "mate": None, "limit": 1000000, "depth": 18}


def pair(b, played, best, loss):
    ps = [study.decision(b, played.split()[0])]
    r = {
        "best": line(b, best, 0.9),
        "played": line(b, played, 0.9 - loss),
        "legal": b.legal_moves.count(),
        "tags": [],
        "refined": False,
        "version": db.VERSION,
        "loss": loss,
        "label": "Critical",
        "cpLoss": 0,
    }
    return ps, r


@pytest.mark.parametrize(
    "loss,label",
    [
        (0, "Excellent"),
        (0.02, "Excellent"),
        (0.020001, "Good"),
        (0.05, "Good"),
        (0.050001, "Inaccuracy"),
        (0.10, "Inaccuracy"),
        (0.100001, "Mistake"),
        (0.20, "Mistake"),
        (0.200001, "Blunder"),
        (None, "Unclassified"),
    ],
)
def test_thresholds(loss, label):
    assert grades.base(loss) == label


def test_compatible_reinterpretation_and_context():
    ps, r = pair(chess.Board(), "e2e4", "e2e4", 0)
    assert grades.classify(ps, 0, r)["label"] == "Book"
    assert r["label"] == "Critical"
    assert grades.classify(ps, 0, {**r, "version": "old"})["loss"] is None
    assert grades.classify(ps, 0, {**r, "played": {}})["loss"] is None
    assert grades.classify(ps, 0, {**r, "loss": 0.3})["loss"] is None
    assert grades.classify(ps, 0, {**r, "best": {**r["best"], "bound": True}})["loss"] is None
    assert grades.classify(ps, 0, {**r, "legal": 1})["label"] == "Forced"
    ps, r = pair(chess.Board(), "e2e4", "d2d4", 0.4)
    prev = {"best": {"e": 0.55}, "played": {"e": 0.1}, "loss": 0.45}
    assert grades.classify(ps, 0, r, prev)["label"] == "Miss"
    assert grades.classify(ps, 0, r, {**prev, "best": {"e": 0.1}})["label"] == "Blunder"
    assert grades.classify(ps, 0, r)["label"] == "Blunder"
    assert grades.classify(ps, 0, {**r, "tags": ["Allowed forced mate"]}, prev)["label"] == "Blunder"
    ps, r = pair(chess.Board(), "g1f3", "e2e4", 0.10)
    result = grades.classify(ps, 0, r)
    assert result["needsCheck"] and result["label"] == "Inaccuracy" and "Strategy" in result["subsets"]
    for b in [chess.Board(), chess.Board().mirror()]:
        p, r = pair(b, "a2a3" if b.turn else "a7a6", "d2d4" if b.turn else "d7d5", 0.19)
        assert grades.classify(p, 0, r)["label"] == "Mistake"


def test_verified_specials_with_synthetic_search_budgets():
    b = chess.Board("7k/5q2/4N3/5R2/5Q2/8/K7/3r4 w - - 0 1")
    pv = "f5h5 f7h5 f4f8 h8h7 f8g7"
    ps, r = pair(b, pv, pv, 0)
    alt = [line(b, m.uci(), 0.3) for m in b.legal_moves if m.uci() != "f5h5"][:2]
    r["alternatives"] = [r["best"], *alt]
    assert grades.classify(ps, 0, r)["label"] == "Great"
    a = b.copy()
    a.push_uci("f5h5")
    defenses = [line(a, m.uci(), 0.1) for m in a.legal_moves]
    r["defenses"] = defenses
    assert grades.classify(ps, 0, r)["label"] == "Brilliant"
    assert not grades.sacrifice(b, {**r, "defenses": defenses[:-1]})
    assert not grades.sacrifice(b, {**r, "defenses": [{**d, "e": 0.6} for d in defenses]})
    assert not grades.sacrifice(b, {**r, "played": line(b, "f5h5 f7h5 f4b8 h8h7", 0.9)})
    alt[0]["e"] = 0.86
    assert grades.classify(ps, 0, r)["label"] == "Best"
    b = chess.Board("7k/1r6/6K1/4N3/R4Q2/8/8/8 w - - 0 1")
    ps, r = pair(b, "a4a8 b7b8", "a4a3", 0.04)
    assert grades.classify(ps, 0, r)["label"] == "Tricky"
    r["played"]["depth"] = 10
    assert not grades.tricky(b, r)
    ps, r = pair(b, "e5f7 b7f7", "a4a3", 0.04)
    assert not grades.tricky(b, r)


def test_relations_replay_and_repetition():
    b = chess.Board("5k2/8/8/4N3/7q/8/8/K7 w - - 0 1")
    frames = study.explain(b, ["e5g6", "f8g8", "g6h4"])
    assert frames[0]["preview"]["arrows"] == ["e5g6"]
    assert set(frames[0]["observed"]["targets"]) == {"f8", "h4"}
    assert frames[0]["post"] == frames[1]["pre"]
    assert frames[0]["root"] == frames[1]["root"] and frames[0]["history"] != frames[1]["history"]
    assert frames[1]["side"] == "black" and frames[-1]["san"] == "Nxh4"
    pin = chess.Board("4k3/4n3/8/8/8/8/8/R6K w - - 0 1")
    assert study.explain(pin, ["a1e1"])[0]["observed"]["kind"] == "absolute pin"
    with pytest.raises(ValueError):
        study.explain(pin, ["e7g6"])
    relative = chess.Board("4q2k/4n3/8/8/8/8/8/R6K w - - 0 1")
    assert study.explain(relative, ["a1e1"])[0]["observed"]["kind"] == "relative pin"
    defense = chess.Board("7k/8/8/8/8/5n2/3B4/R6K w - - 0 1")
    assert study.explain(defense, ["a1d1"])[0]["observed"]["kind"] == "defense"
    unpinned = chess.Board("5k2/4n3/8/8/8/8/8/R6K w - - 0 1")
    assert study.explain(unpinned, ["a1e1"])[0]["observed"]["kind"] == "attack"
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, TACTIC)
        g = db.game(c, 1)
        repeat = ["g1f3", "g8f6", "f3g1", "f6g8"] * 4
        b, ps = study.replay(g, 0, repeat)
        assert b.is_fivefold_repetition() and ps[-1]["terminal"] == "FIVEFOLD_REPETITION"
        with pytest.raises(ValueError):
            study.replay(g, 0, [*repeat, "a2a3"])
        with pytest.raises(ValueError):
            study.replay({**g, "result": "*"}, 0, ["d2d4"])
        with pytest.raises(ValueError):
            study.replay(g, 7, ["a2a3"])
    promotion = chess.Board("7k/P7/8/8/8/8/8/4K3 w - - 0 1")
    for u in "qrbn":
        assert study.explain(promotion.copy(), ["a7a8" + u])[0]["post"].startswith(u.upper())


def test_trajectory_and_aggregate_version():
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, TACTIC)
        g = db.game(c, 1)
        jid = jobs.enqueue(c, g, db.Settings(), sha=db.SHA)
        ps = db.load(g["plies"])
        _, r = pair(chess.Board(), "e2e4", "e2e4", 0)
        db.insert(c, "results", job=jid, ply=0, history=ps[0]["history"], data=db.dump(r))
        d = reports.detail(c, db.game(c, 1))
        assert d["stats"]["white"]["labels"] == {"Book": 1}
        assert d["stats"]["white"]["version"] == "2.0" and d["stats"]["white"]["n"] == 1
        assert d["stats"]["black"]["quality"] is None
        c.execute("update results set history='wrong'")
        assert not reports.detail(c, db.game(c, 1))["scores"]


def test_isolated_stockfish_branch():
    with db.db(True) as c:
        c.execute(
            "update settings set value=?",
            (db.Settings(sync=False, auto=False, hash=32, threads=1).model_dump_json(),),
        )
        ingest.ingest(c, PLAYER, TACTIC)
    with TestClient(app, base_url="http://localhost") as client:

        def post(gid=1, **args):
            return client.post(
                f"/api/games/{gid}/explore",
                headers={"x-plytrace": "1"},
                json={"anchor": 0, "moves": ["d2d4", "d7d5"], **args},
            )

        def state():
            return [client.get("/api/" + p).json() for p in ["games/1", "analytics", "practice"]]

        original = state()
        for bad in [{"fen": "other"}, {"engine": "custom"}, {"nodes": 1000}, {"moves": ["e2e4"] * 65}]:
            assert post(**bad).status_code == 422
        assert post(99).status_code == 400 and post(moves=["d2d5"]).status_code == 400
        assert post(anchor=7, moves=["d2d4"]).status_code == 400
        if not db.ENGINE.exists():
            pytest.skip("Verified engine unavailable")
        jid = post().json()["id"]
        assert post().json()["id"] == jid
        for _ in range(240):
            result = client.get("/api/focus/" + str(jid)).json()
            if result.get("score"):
                break
            time.sleep(0.1)
        assert result["score"]["played"]["pv"][0] == "d7d5"
        assert result["score"]["classifier"] == "2.0" and result["nodes"] == 100000
        assert post().json() == {"id": jid, "cached": True}
        assert original == state()
