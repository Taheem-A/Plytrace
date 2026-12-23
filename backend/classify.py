"""Plytrace 2.0. A reproducible view over immutable v1 search evidence."""

import json
from pathlib import Path

import chess

from .db import VERSION
from .engine import checking_fork, material
from .motifs import positional, relation

CLASSIFIER = "2.0"
BOOK: dict[str, str] = {}
for sequence, title in sorted(
    json.loads(Path(__file__).with_name("openings.json").read_text(encoding="utf8")).items(),
    key=lambda item: len(item[0]),
):
    moves = sequence.split()
    for length in range(1, len(moves) + 1):
        BOOK.setdefault(" ".join(moves[:length]), title)
BANDS = (0.02, 0.05, 0.10, 0.20)


def base(loss, preferred=False):
    if loss is None:
        return "Unclassified"
    if preferred:
        return "Best"
    for cutoff, name in zip(BANDS, ("Excellent", "Good", "Inaccuracy", "Mistake"), strict=True):
        if loss <= cutoff:
            return name
    return "Blunder"


def opportunity(previous, best, played):
    if (
        not previous
        or not previous.get("played")
        or previous.get("loss") is None
        or previous["loss"] < 0.20
    ):
        return False
    return (
        1 - previous["best"]["e"] <= 0.60
        and 1 - previous["played"]["e"] >= 0.80
        and best["e"] >= 0.80
        and played["e"] <= 0.60
        and best["e"] - played["e"] >= 0.20
    )


def verified_gap(r):
    a = r.get("alternatives", [])
    if len(a) < 3 or r["legal"] < 3 or r["loss"] > 0.02:
        return False
    if len({l["limit"] for l in a}) != 1 or len({l["pv"][0] for l in a}) != len(a):
        return False
    if not all(
        not l["bound"] and l["e"] is not None and l["depth"] >= 16 and l["limit"] >= 900000 for l in a
    ):
        return False
    return (
        a[0]["pv"][0] == r["played"]["pv"][0] == r["best"]["pv"][0]
        and abs(a[0]["e"] - r["best"]["e"]) <= 0.05
        and a[0]["e"] >= 0.45
        and a[0]["e"] - max(l["e"] for l in a[1:]) >= 0.18
    )


def sacrifice(board, r):
    """Require an accepted clean piece offer and independent coverage of every defense."""
    if not verified_gap(r) or r["best"]["e"] < 0.55:
        return False
    b = board.copy()
    pv = r["played"]["pv"]
    if len(pv) < 4:
        return False
    first = b.parse_uci(pv[0])
    if b.is_capture(first) or b.piece_type_at(first.from_square) not in (2, 3, 4, 5):
        return False
    side = 1 if b.turn else -1
    initial = material(b)
    b.push(first)
    defenses = r.get("defenses", [])
    if not 2 <= b.legal_moves.count() <= 3 or len(defenses) != b.legal_moves.count():
        return False
    if {m.uci() for m in b.legal_moves} != {d["pv"][0] for d in defenses}:
        return False
    if any(
        d["bound"] or d["depth"] < 14 or d["limit"] < 900000 or d["e"] is None or d["e"] > 0.45
        for d in defenses
    ):
        return False
    reply = b.parse_uci(pv[1])
    if reply.to_square != first.to_square or not b.is_capture(reply):
        return False
    b.push(reply)
    if (material(b) - initial) * side > -3 or b.is_capture(b.parse_uci(pv[2])):
        return False
    for u in pv[2:]:
        if b.is_game_over():
            return False
        b.push_uci(u)
    return (b.is_checkmate() and b.turn != board.turn) or (material(b) - initial) * side >= 1


def tricky(board, r):
    best = r["best"]
    p = r["played"]
    if not 0.02 < r["loss"] <= 0.05 or p["e"] < 0.35 or p["depth"] < 14 or p["limit"] < 100000:
        return False
    m = board.parse_uci(p["pv"][0])
    forward = chess.square_rank(m.to_square) - chess.square_rank(m.from_square)
    if (
        forward * (1 if board.turn else -1) <= 0
        or board.is_capture(m)
        or not board.gives_check(m)
        or board.gives_check(board.parse_uci(best["pv"][0]))
    ):
        return False
    b = board.copy()
    b.push(m)
    return len(p["pv"]) >= 2 and [a.uci() for a in b.legal_moves] == [p["pv"][1]]


def classify(ps, i, raw, previous=None):
    r = {
        **raw,
        "classifier": CLASSIFIER,
        "rawLabel": raw.get("label"),
        "context": "",
        "needsCheck": False,
        "subsets": [ps[i]["phase"]],
    }
    loss = r.get("loss")
    r["base"] = r["label"] = "Unclassified"
    if r.get("version") != VERSION or loss is None:
        r.update(loss=None, needsCheck=True)
        return r
    best, p = r["best"], r.get("played")
    # Old numeric summaries may lack PVs. Never infer special context from a name.
    if not p or not p.get("pv") or not best.get("pv"):
        r.update(loss=None, needsCheck=True)
        return r
    if (
        p["pv"][0] != ps[i]["uci"]
        or p["bound"]
        or best["bound"]
        or None in (p["e"], best["e"])
        or p["limit"] != best["limit"]
        or p["e"] - best["e"] > 0.002
        or p["pv"][0] == best["pv"][0]
        and p["e"] != best["e"]
        or not (0 <= best["e"] <= 1 and 0 <= p["e"] <= 1)
        or abs(max(0, best["e"] - p["e"]) - loss) > 1e-6
    ):
        r.update(loss=None, needsCheck=True)
        return r
    b = chess.Board(ps[i]["pre"])
    m = b.parse_uci(p["pv"][0])
    preferred = p["pv"][0] == best["pv"][0]
    if r["legal"] == 1:
        r.update(label="Forced", base="Forced")
        return r
    r["base"] = r["label"] = base(loss, preferred)
    r["needsCheck"] = not r["refined"] and (
        loss >= 0.20 or any(abs(loss - x) <= 0.003001 for x in BANDS)
    )
    tags = r["tags"] = [t for t in r["tags"] if t != "Only strong move"]
    mate = any("mate" in t for t in tags)
    fork = checking_fork(b, p["pv"]) or checking_fork(b, best["pv"])
    tactical = (
        mate
        or tricky(b, r)
        or fork
        or b.is_check()
        or any(l["mate"] is not None or "#" in l["san"][0] for l in [best, p])
    )
    tactic = (
        "The king starts in check."
        if b.is_check()
        else "Checking fork verified by legal replay."
        if fork
        else ""
    )
    observations = []
    targets = []
    for l in (p,) if preferred else (p, best):
        bb = b.copy()
        first = bb.push_uci(l["pv"][0])
        info = relation(bb, first)
        if info and info["kind"] != "check" and not (l is p and ps[i].get("terminal")):
            observations.append(info["reason"] if preferred else f"{l['san'][0]} · {info['reason']}")
            if info["kind"] == "attack":
                targets.append(info["targets"][0])
            if info["kind"] in ("relative pin", "absolute pin", "fork", "defense") or any(
                bb.piece_type_at(chess.parse_square(q)) == chess.QUEEN for q in info["targets"]
            ):
                tactical = True
        if len(l["pv"]) >= 2:
            reply = bb.parse_uci(l["pv"][1])
            if bb.is_capture(reply) and bb.piece_type_at(reply.to_square) in (2, 3, 4, 5):
                bb.push(reply)
                if not any(a.to_square == reply.to_square for a in bb.legal_moves):
                    tactic = f"{l['san'][1]} captures a piece without an immediate legal recapture."
                    tactical = True
    if tactical:
        r["subsets"].append("Tactics")
    pos = positional(b, m)
    if not tactical and pos and not b.gives_check(m):
        r["subsets"].append("Strategy")
    if len(targets) == 2 and targets[0] == targets[1]:
        piece = b.piece_type_at(chess.parse_square(targets[0]))
        if piece:
            observations = [
                f"{p['san'][0]} and {best['san'][0]} both attack the {chess.piece_name(piece)} on {targets[0]}."
            ]
    r["observation"] = " ".join(observations) or (pos if not mate else "")
    r["tactic"] = tactic

    def context(label, reason):
        r.update(label=label, context=reason)

    if "Allowed forced mate" in tags:
        reason = f"After {p['san'][0]}, the engine finds forced mate. {best['san'][0]} avoids that mating score."
        if len(p["pv"]) >= 2:
            actual = b.copy()
            actual.push(m)
            reply = actual.parse_uci(p["pv"][1])
            alternative = b.copy()
            block = alternative.push_uci(best["pv"][0])
            if (
                actual.gives_check(reply)
                and chess.between(reply.from_square, reply.to_square) & chess.BB_SQUARES[block.to_square]
                and alternative.piece_at(reply.from_square) == actual.piece_at(reply.from_square)
                and not alternative.is_legal(reply)
            ):
                actual.push(reply)
                effect = "is checkmate" if actual.is_checkmate() else "gives check"
                reason = f"After {p['san'][0]}, {p['san'][1]} {effect}. {best['san'][0]} blocks the route from {chess.square_name(reply.from_square)} to {chess.square_name(reply.to_square)}."
        context("Blunder", reason)
    elif opportunity(previous, best, p):
        context(
            "Miss",
            f"The previous error opened a winning chance. This line gives up {(best['e'] - p['e']) * 100:.1f} expected points per 100.",
        )
    elif not mate and verified_gap(r):
        gap = r["alternatives"][0]["e"] - max(a["e"] for a in r["alternatives"][1:])
        if sacrifice(b, r):
            context(
                "Brilliant",
                "A piece is offered and taken without immediate recapture. The line recovers material or mates, and all legal defenses were checked.",
            )
        else:
            context(
                "Great",
                f"Only this move leads the deep candidates by {gap * 100:.1f} percentage points.",
            )
    elif not mate and tricky(b, r):
        context(
            "Tricky",
            "A forward check leaves exactly one legal reply. The preferred move uses a different, non-checking approach.",
        )
    elif not mate and loss <= 0.05 and i < 64 and ps[0]["pre"] == chess.STARTING_FEN:
        title = BOOK.get(" ".join(x["uci"] for x in ps[: i + 1]))
        if title:
            context("Book", "Exact Lichess opening line prefix · " + title)
    return r


def interpreted(c, g, ps, cfg):
    if not cfg or cfg.get("version") != VERSION:
        return {}
    out: dict[int, dict] = {}
    for i, h, data in c.execute(
        "select ply,history,data from results where job=? order by ply", (g["active"],)
    ):
        if i < len(ps) and h == ps[i]["history"]:
            raw = json.loads(data)
            if raw.get("version") == VERSION and all(
                raw.get(k, {}).get("pv") for k in ("best", "played")
            ):
                out[i] = classify(ps, i, raw, out.get(i - 1))
    return out
