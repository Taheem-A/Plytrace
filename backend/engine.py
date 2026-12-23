"""Native, digest-pinned engine. All analysis callers supply a replayed game."""

import hashlib
import os
import threading
import time
from pathlib import Path

import chess
import chess.engine

from .db import SHA, VERSION, Settings, load


def verify(path: str):
    p = Path(path)
    if (
        not p.is_absolute()
        or str(p).startswith(("\\\\", "//"))
        or ".." in p.parts
        or p.is_symlink()
        or (os.name == "nt" and p.suffix.lower() != ".exe")
    ):
        raise ValueError("Choose an absolute local Stockfish executable")
    if not p.is_file():
        raise ValueError("Stockfish missing. Run setup or select a verified engine in Settings.")
    with p.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    if sha not in (SHA, os.getenv("PLYTRACE_TRUST_SHA256", "").lower()):
        raise ValueError("Engine hash not trusted. See README before selecting another build.")
    return sha


def root(game, index):
    b = chess.Board(game["start"])
    plies = load(game["plies"])
    if index < 0 or index >= len(plies):
        raise ValueError("Select a recorded decision")
    for p in plies[:index]:
        b.push_uci(p["uci"])
    if b.fen() != plies[index]["pre"] or b.is_game_over():
        raise ValueError("Invalid decision history")
    return b


def material(b):
    return sum(
        (len(b.pieces(p, True)) - len(b.pieces(p, False))) * value
        for p, value in enumerate([0, 1, 3, 3, 5, 9])
        if p
    )


def checking_fork(board, pv):
    """Narrow observed motif, never asserts the line is forced."""
    if len(pv) < 3:
        return False
    b = board.copy()
    a, b_reply, c = [chess.Move.from_uci(u) for u in pv[:3]]
    if b.piece_type_at(a.from_square) != chess.KNIGHT or c.from_square != a.to_square:
        return False
    b.push(a)
    if (
        not b.is_check()
        or c.to_square not in b.attacks(a.to_square)
        or b.piece_type_at(c.to_square) not in (chess.QUEEN, chess.ROOK)
        or b.color_at(c.to_square) != b.turn
    ):
        return False
    if b_reply.from_square == c.to_square or b_reply.to_square == c.to_square:
        return False
    b.push(b_reply)
    if not b.is_legal(c):
        return False
    b.push(c)
    return not any(m.to_square == c.to_square for m in b.legal_moves)


def evidence(board, moves):
    b = board.copy()
    facts = []
    san = []
    baseline = material(b)
    for m in moves:
        if b.is_game_over():
            break
        if m not in b.legal_moves:
            raise ValueError("Engine line failed legal replay")
        name = b.san(m)
        san.append(name)
        events = []
        if b.is_capture(m):
            piece = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square)
            events.append(f"captures a {chess.piece_name(piece)}")
        if m.promotion:
            events.append("promotes to " + chess.piece_name(m.promotion))
        b.push(m)
        if b.is_checkmate():
            events.append("delivers checkmate")
        elif b.is_check():
            events.append("gives check")
        if events and len(san) <= 6:
            facts.append(name + " " + " and ".join(events))
    if material(b) != baseline:
        diff = material(b) - baseline
        facts.append(
            f"After {len(san)} {'half-move' if len(san) == 1 else 'half-moves'}, {'White' if diff > 0 else 'Black'} gains {abs(diff)} material {'point' if abs(diff) == 1 else 'points'}"
        )
    return san, facts


def expectation(wdl):
    w, d, l = wdl
    return (w + d / 2) / (w + d + l) if w + d + l else None


def line(b, info, limit):
    moves = info.get("pv", [])
    score = info.get("score")
    if not moves or score is None:
        raise ValueError("No scored engine line")
    san, facts = evidence(b, moves)
    if not san:
        raise ValueError("Search root is terminal")
    truncated = len(moves) - len(san)
    moves = moves[: len(san)]
    pov = score.pov(b.turn)
    cp, mate = pov.score(), pov.mate()
    native = info["wdl"].pov(b.turn) if info.get("wdl") else None
    wdl = [native.wins, native.draws, native.losses] if native else None
    e = float(mate > 0) if mate is not None else expectation(wdl) if wdl else None
    after = b.copy()
    after.push(moves[0])
    outcome = after.outcome()
    if outcome:
        e = 0.5 if outcome.winner is None else float(outcome.winner == b.turn)
    sign = 1 if b.turn else -1
    return {
        "cp": cp,
        "mate": mate,
        "whiteCP": cp * sign if cp is not None else None,
        "whiteMate": mate * sign if mate is not None else None,
        "wdl": wdl,
        "e": e,
        "trimmedAfterTerminal": truncated,
        "bound": bool(
            info.get("lowerbound") or info.get("upperbound") or (truncated and mate is not None)
        ),
        "limit": limit,
        "depth": info.get("depth"),
        "nodes": info.get("nodes"),
        "seconds": info.get("time"),
        "nps": info.get("nps"),
        "pv": [m.uci() for m in moves],
        "san": san,
        "facts": facts,
    }


class Engine:
    def __init__(self, s: Settings):
        sha = verify(s.engine)
        self.proc = chess.engine.SimpleEngine.popen_uci([s.engine], timeout=30)
        try:
            opts = self.proc.options
            name = self.proc.id.get("name", "")
            if not name.startswith("Stockfish") or not all(
                k in opts for k in ("Threads", "Hash", "MultiPV", "EvalFile", "UCI_ShowWDL")
            ):
                raise ValueError("Stockfish with native WDL and NNUE required")
            options = {"Threads": s.threads, "Hash": s.hash, "UCI_ShowWDL": True}
            self.proc.configure(options)
            sample = self.search(chess.Board(), 10000)[0]
            if not sample["wdl"]:
                raise ValueError("No native WDL from engine")
            self.meta = {
                "name": name,
                "path": s.engine,
                "sha": sha,
                "options": options,
                "networks": [o.default for k, o in opts.items() if k.startswith("EvalFile")],
                "version": VERSION,
                "model": "native UCI_ShowWDL",
                "source": "https://github.com/official-stockfish/Stockfish/"
                + ("tree/sf_19" if sha == SHA else "releases"),
                "library": chess.__version__,
            }
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            self.proc.quit()
        except (chess.engine.EngineError, TimeoutError, OSError, RuntimeError):
            return
        finally:
            self.proc.close()

    def search(self, b, nodes, move=None, count=1):
        # Read discrete info reports. Aggregated dicts can retain an old bound flag.
        timer = threading.Timer(60, self.proc.close)
        timer.daemon = True
        timer.start()
        try:
            return self._search(b, nodes, move, count)
        finally:
            timer.cancel()

    def _search(self, b, nodes, move, count):
        latest = {}
        exact = {}
        deadline = time.monotonic() + 60
        with self.proc.analysis(
            b,
            chess.engine.Limit(nodes=nodes, time=45),
            game=object(),
            root_moves=[move] if move else None,
            multipv=count,
        ) as stream:
            for info in stream:
                if time.monotonic() > deadline:
                    raise TimeoutError("Engine exceeded deadline")
                if info.get("pv") and "score" in info:
                    k = info.get("multipv", 1)
                    latest[k] = info
                    if not (info.get("lowerbound") or info.get("upperbound")):
                        exact[k] = info
            final = stream.wait()
        lines = [line(b, latest[k], nodes) for k in sorted(latest)]
        if not lines or 1 not in latest or (move and lines[0]["pv"][0] != move.uci()):
            raise ValueError("No valid root line")
        if (
            count == 1
            and lines[0]["bound"]
            and 1 in exact
            and exact[1]["pv"][0] == latest[1]["pv"][0] == final.move
        ):
            lines[0]["completedIteration"] = line(b, exact[1], nodes)
        return lines


def completed(report, minimum):
    """Only consider a completed iteration from the refined, same-root search."""
    previous = report.get("completedIteration")
    if not previous or previous["nodes"] < minimum or previous["mate"] != report["mate"]:
        return report
    if previous["e"] is None or report["e"] is None or abs(previous["e"] - report["e"]) > 0.03:
        return report
    return {
        **previous,
        "interruptedBound": {k: v for k, v in report.items() if k != "completedIteration"},
    }


THRESHOLDS = [0.02, 0.05, 0.12, 0.25]


def label(loss):
    for t, name in zip(THRESHOLDS, ["Close", "Playable", "Slip", "Error"]):
        if loss <= t:
            return name
    return "Critical"


def compare(engine, b, uci, nodes):
    move = b.parse_uci(uci)
    legal = b.legal_moves.count()
    searches = []

    def pair(limit):
        best = engine.search(b, limit)[0]
        played = best if best["pv"][0] == uci else engine.search(b, limit, move)[0]
        if limit > nodes:
            played = completed(played, nodes)
            best = played if best["pv"][0] == uci else completed(best, nodes)
        diff = round(best["e"] - played["e"], 6) if None not in (best["e"], played["e"]) else None
        bad = (
            best["bound"]
            or played["bound"]
            or diff is None
            or diff < -0.002
            or (best["mate"] is None and (played["mate"] or 0) > 0)
            or ((best["mate"] or 0) < 0 and played["mate"] is None)
        )
        events = []
        if (best["mate"] or 0) > 0 and (played["mate"] or 0) <= 0:
            events.append("Lost forced mate")
        if (best["mate"] or 0) >= 0 and (played["mate"] or 0) < 0:
            events.append("Allowed forced mate")
        searches.append({"best": best, "played": played, "delta": diff, "invalid": bad})
        return best, played, diff, bad, events

    best, played, diff, bad, events = pair(nodes)
    limit = min(5000000, round(nodes * 10 / 3))
    if bad or events or diff >= 0.20 or any(abs(diff - t) <= 0.003 for t in (*THRESHOLDS, 0.10, 0.20)):
        old = diff
        was_bad = bad
        best, played, diff, bad, events = pair(limit)
        if (
            not was_bad
            and not bad
            and abs(old - diff) > 0.08
            and (
                label(old) != label(diff)
                or any(min(old, diff) <= t < max(old, diff) for t in (0.10, 0.20))
            )
        ):
            bad = True
    loss = None if bad else max(0, diff)
    name = (
        "Unclassified"
        if bad
        else "Forced"
        if legal == 1
        else "Preferred"
        if best is played
        else label(loss)
    )
    if bad:
        events = []
    if not bad and checking_fork(b, best["pv"]):
        events.append("Checking knight fork in preferred line")
    alts = []
    if legal > 1 and (events or (loss or 0) > 0.05 or nodes >= 1000000):
        alts = engine.search(b, min(limit, 1000000), count=min(legal, 3))
        if (
            not bad
            and loss is not None
            and loss <= 0.02
            and len(alts) == min(3, legal)
            and alts[0]["pv"][0] == uci
            and all(
                not a["bound"] and a["e"] is not None and a["depth"] >= 16 and a["limit"] >= 900000
                for a in alts
            )
            and alts[0]["e"] - max(a["e"] for a in alts[1:]) > 0.15
        ):
            events.append("Only strong move")
    defenses = []
    if (
        not bad
        and nodes >= 1000000
        and legal >= 3
        and best is played
        and not b.is_capture(move)
        and b.piece_type_at(move.from_square) in (2, 3, 4, 5)
        and len(played["pv"]) >= 4
    ):
        after = b.copy()
        after.push(move)
        count = after.legal_moves.count()
        if 2 <= count <= 3 and after.parse_uci(played["pv"][1]).to_square == move.to_square:
            defenses = engine.search(after, 1000000, count=count)
    cp = None if bad or None in (best["cp"], played["cp"]) else max(0, best["cp"] - played["cp"])
    return {
        "best": best,
        "played": played,
        "loss": loss,
        "cpLoss": cp,
        "label": name,
        "tags": events,
        "alternatives": alts,
        "defenses": defenses,
        "refined": len(searches) > 1,
        "searches": searches,
        "legal": legal,
        "version": VERSION,
    }
