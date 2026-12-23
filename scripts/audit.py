"""Offline read-only consistency checks on finished personal reviews. Prints counts only."""

import io
import sqlite3
from collections import Counter

import chess
import chess.pgn

from backend import db, reports, training


def audit():
    path = db.HOME / "study.sqlite"
    c = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    c.execute("begin")
    try:
        assert c.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert not c.execute("pragma foreign_key_check").fetchall()
        owner = db.settings(c).owner
        stats = Counter()
        for row in c.execute(
            "select g.* from games g join jobs j on j.id=g.active where g.owner=? and j.status='completed'",
            (owner,),
        ):
            g = dict(row)
            stats["reviews"] += 1
            view = reports.detail(c, g.copy())
            assert len(view["scores"]) == g["total"]
            raw = chess.pgn.read_game(io.StringIO(g["raw"]))
            annotated = chess.pgn.read_game(io.StringIO(reports.annotated(c, g.copy())))
            assert raw and annotated and not raw.errors and not annotated.errors
            assert list(raw.mainline_moves()) == list(annotated.mainline_moves())
            b = raw.board()
            main = list(raw.mainline_moves())
            rows = c.execute("select * from results where job=? order by ply", (g["active"],)).fetchall()
            assert len(rows) == len(main) == g["total"]
            for i, (move, p, r) in enumerate(zip(main, db.load(g["plies"]), rows, strict=True)):
                assert (
                    p["pre"] == b.fen()
                    and move.uci() == p["uci"]
                    and p["history"] == r["history"]
                    and i == r["ply"]
                )
                data = db.load(r["data"])
                stats["plies"] += 1
                stats[view["scores"][i]["label"]] += 1
                assert data["played"]["pv"][0] == move.uci()
                for l in [data["best"], data["played"], *data["alternatives"]]:
                    root = b.copy()
                    for u, san in zip(l["pv"], l["san"], strict=True):
                        assert not root.is_game_over()
                        assert root.parse_san(san) == root.parse_uci(u)
                        root.push_uci(u)
                    stats["verified lines"] += 1
                    stats["trimmed tails"] += bool(l.get("trimmedAfterTerminal"))
                if data["loss"] is not None:
                    assert not data["best"]["bound"] and not data["played"]["bound"]
                    assert abs(data["loss"] - max(0, data["best"]["e"] - data["played"]["e"])) < 1e-6
                b.push(move)
                assert b.fen() == p["post"]
        stats["exercises"] = len(training.due(c))
        print(dict(stats))
    finally:
        c.close()


if __name__ == "__main__":
    audit()
