"""Fixed synthetic corpus. No database, provider or personal positions."""

import json
import time

import chess

from backend import db, engine

CASES = {
    "quiet": "1. d4 d5 2. Nf3 Nf6 3. e3 e6",
    "tactical": "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. b4 Bxb4 5. c3 Ba5 6. d4 exd4",
    "complex": "1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Bg5 e6 7. f4 Be7 8. Qf3 Qc7 9. O-O-O Nbd7",
    "endgame": "8/3k1p2/1p1p2p1/p6p/P1P2P1P/3K2P1/1P6/8 w - - 0 36",
}


def board(text):
    if "/" in text:
        return chess.Board(text)
    b = chess.Board()
    for word in text.split():
        if not word.endswith("."):
            b.push_san(word)
    return b


def benchmark():
    s = db.Settings(threads=min(4, db.CPU), hash=min(db.MEM, 256))
    e = engine.Engine(s)
    try:
        print(json.dumps({k: e.meta[k] for k in ("sha", "name", "networks", "options")}), flush=True)
        for case, text in CASES.items():
            b = board(text)
            assert b.is_valid()
            for n in [300000, 1500000, 10000000, 30000000] + ([50000000] if case == "tactical" else []):
                start = time.monotonic()
                r = e.search(b, n)[0]
                print(
                    json.dumps(
                        {
                            "case": case,
                            "move": r["san"][0],
                            "wall": round(time.monotonic() - start, 3),
                            **{
                                k: r.get(k)
                                for k in (
                                    "limit",
                                    "actualNodes",
                                    "depth",
                                    "seldepth",
                                    "whiteCP",
                                    "whiteMate",
                                    "wdl",
                                    "nps",
                                    "bound",
                                    "stop",
                                )
                            },
                        }
                    ),
                    flush=True,
                )
    finally:
        e.close()


if __name__ == "__main__":
    benchmark()
