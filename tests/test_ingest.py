import io

import chess
import chess.pgn
import pytest

from backend import db, engine, ingest, reports

from .fixtures import FOOL, OTHERS, PLAYER, TACTIC, archive


@pytest.mark.parametrize(
    "bad",
    [
        "1. e4 *",
        "1. e4",
        "1. e4 nonsense 1-0",
        "1. e4 e9 1-0",
        "1. e5 1-0",
        "1. -- 1-0",
        '[White "broken]\n1. e4 0-1',
        '[Result "*"]\n1. e4 1-0',
        '[Result "0-1"]\n1. e4 1-0',
        '[Result "1-0"]\n1. e4 *',
        "1. f3 e5 2. g4 Qh4# 1-0",
        "1. e4 0-1 1-0",
        "1. e4+ 1-0",
        '[Variant "Atomic"]\n1. e4 1-0',
        '[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n1. e4 1-0',
        '[SetUp "1"]\n[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n1. e4 1-0',
    ],
)
def test_reject(bad):
    with db.db(True) as c, pytest.raises(ValueError):
        ingest.ingest(c, PLAYER, bad, True)


def test_raw_and_identity():
    original = TACTIC.replace("\n", "\r\n")
    batch = original + "\r\n\r\n" + OTHERS
    games = list(ingest.split(batch))
    assert len(games) == 3 and "".join(games) == batch
    with db.db(True) as c:
        for text in games:
            ingest.ingest(c, PLAYER, text)
        assert ingest.ingest(c, PLAYER, TACTIC)["status"] == "Duplicate"
        assert db.game(c, 1)["raw"] == games[0]
        assert db.game(c, 1)["side"] == "black"
        assert ingest.ingest(c, PLAYER, TACTIC.replace("12:01", "12:02"))["id"] == 4
        assert ingest.ingest(c, PLAYER, FOOL)["id"] == 5
        assert "possible duplicate" in ingest.ingest(c, PLAYER, FOOL)["status"]
        a = archive()
        assert ingest.ingest(c, PLAYER, TACTIC, archive=a)["id"] == 1
        assert db.game(c, 1)["rated"] == 1
        assert ingest.ingest(c, PLAYER, TACTIC, archive=a)["status"] == "Duplicate"
        a["url"] += "7"
        assert ingest.ingest(c, PLAYER, TACTIC, archive=a)["id"] != 1


def test_custom_and_special_moves():
    samples = [
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "1. O-O O-O-O 1-0", ["e1g1", "e8c8"]),
        ("8/P7/7k/8/8/8/7K/8 w - - 0 1", "1. a8=N 1/2-1/2", ["a7a8n"]),
        ("8/P7/7k/8/8/8/7K/8 w - - 0 1", "1. a8=Q 1-0", ["a7a8q"]),
        ("7k/5K2/8/6Q1/8/8/8/8 w - - 0 1", "1. Qg6 1/2-1/2", ["g5g6"]),
    ]
    for fen, moves, ucis in samples:
        b, g, _h, _r, t = ingest.parse(f'[SetUp "1"]\n[FEN "{fen}"]\n\n{moves}')
        ps = ingest.replay(b, g, t, "?")
        assert [p["uci"] for p in ps] == ucis and ps[0]["pre"] == fen
        assert ps[-1]["post"] == b.fen()
    assert b.is_stalemate()
    b, g, _h, _r, t = ingest.parse("1. e4 a6 2. e5 d5 3. exd6 1-0")
    ps = ingest.replay(b, g, t, "?")
    assert not b.piece_at(chess.D5) and ps[-1]["uci"] == "e5d6"


def test_repetition_history():
    text = "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 5. d4 1/2-1/2"
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, text, True)
        game = db.game(c, 1)
        p = db.load(game["plies"])
        assert engine.root(game, 8).is_repetition(3)
        assert not chess.Board(p[8]["pre"]).is_repetition(3)
        assert p[8]["history"] != p[0]["history"]
        assert reports.analytics(c, reports.Filters())["timeline"] == []


def test_stats():
    with db.db(True) as c:
        ingest.ingest(c, PLAYER, TACTIC, archive=archive())
        for raw in [FOOL, *ingest.split(OTHERS)]:
            ingest.ingest(c, PLAYER, raw)
        with pytest.raises(ValueError):
            ingest.ingest(c, PLAYER, "1. e4 1-0")
        ingest.ingest(c, PLAYER, "1. e4 1-0", True)

        def stats(**kw):
            return reports.analytics(c, reports.Filters(**kw))

        r = stats()
        assert r["outcomes"] == {"Win": 1, "Loss": 2, "Draw": 1}
        assert r["stats"]["total"] == 11 and r["stats"]["quality"] is None
        assert stats(pool="rapid", rated="1")["timeline"][0]["rating"] == 1000
        assert not stats(pool="blitz")["timeline"]
        assert len(stats(side="black")["timeline"]) == 2
        assert len(stats(until="2025-05-16")["timeline"]) == 2
        assert len(stats(opening="Italian Game")["timeline"]) == 1
        assert stats()["unscored"] == 4
        assert chess.pgn.read_game(io.StringIO(reports.annotated(c, db.game(c, 1)))).errors == []
        assert db.load(db.game(c, 1)["plies"])[3]["spent"] == 8
        assert all(p["spent"] is None for p in db.load(db.game(c, 2)["plies"]))
        assert not stats(since="2026-12-01")["timeline"]


def test_clock_gap_and_invalid():
    raw = TACTIC.replace("0:09:58", "0:11:00").replace("{[%clk 0:10:00]}", "")
    b, g, h, _r, t = ingest.parse(raw)
    ps = ingest.replay(b, g, t, h["TimeControl"])
    assert ps[3]["spent"] is ps[4]["spent"] is None
