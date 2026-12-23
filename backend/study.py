"""Study sessions can only start at a persisted, completed mainline prefix."""

import chess

from .db import digest, load
from .motifs import positional, relation


def anchor(g, n):
    if (
        g["result"] not in ("1-0", "0-1", "1/2-1/2")
        or g["variant"] != "standard"
        or not 0 <= n <= g["total"]
        or not g["total"]
    ):
        raise ValueError("A completed game anchor is required")
    ps = load(g["plies"])
    if len(ps) != g["total"]:
        raise ValueError("Incomplete game")
    b = chess.Board(g["start"])
    for p in ps[:n]:
        b.push_uci(p["uci"])
    if n and b.fen() != ps[n - 1]["post"]:
        raise ValueError("History mismatch")
    return b


def history(b):
    h = digest(b.root().fen())
    for m in b.move_stack:
        h = digest([h, m.uci()])
    return h


def decision(b, u, history_key=None):
    if b.is_game_over() or len(u) not in (4, 5):
        raise ValueError("Choose a legal move before game end")
    m = b.parse_uci(u)
    if not m or m.uci() != u:
        raise ValueError("Invalid UCI")
    return {
        "pre": b.fen(),
        "san": b.san(m),
        "uci": u,
        "num": str(b.fullmove_number) + ("." if b.turn else "..."),
        "side": "white" if b.turn else "black",
        "phase": "Variation",
        "history": history_key or history(b),
    }


def replay(g, n, moves):
    b = anchor(g, n)
    ps = load(g["plies"])[:n]
    history_key = history(b)
    for u in moves:
        p = decision(b, u, history_key)
        history_key = digest([history_key, u])
        b.push_uci(u)
        p.update(post=b.fen(), terminal=b.outcome().termination.name if b.outcome() else None)
        ps.append(p)
    return b, ps


def explain(b, moves):
    root = history(b)
    # The first history digest identifies the persisted prefix, even on a repetition.
    key = digest([root, moves])
    frames = []
    history_key = root
    for i, u in enumerate(moves):
        p = decision(b, u, history_key)
        history_key = digest([history_key, u])
        m = b.parse_uci(u)
        text = positional(b, m)
        target = m.to_square
        if b.is_capture(m):
            if b.is_en_passant(m):
                target += -8 if b.turn else 8
            text = f"{p['san']} captures a {chess.piece_name(b.piece_type_at(target))} on {chess.square_name(target)}."
        preview = {
            "kind": "next move",
            "reason": text or f"Illustration · {p['num']}{p['san']}",
            "arrows": [u[:4]],
            "targets": [chess.square_name(target)],
        }
        b.push(m)
        info = relation(b, m)
        if b.is_checkmate():
            info = {
                "kind": "checkmate",
                "reason": "Checkmate. There is no legal escape.",
                "arrows": [
                    chess.square_name(c) + chess.square_name(b.king(b.turn)) for c in b.checkers()
                ],
                "targets": [chess.square_name(b.king(b.turn))],
            }
        frames.append(
            {
                **p,
                "index": i,
                "root": root,
                "line": key,
                "post": b.fen(),
                "preview": preview,
                "observed": info,
                "confidence": "legal replay",
                "terminal": b.outcome().termination.name if b.outcome() else None,
            }
        )
    return frames
