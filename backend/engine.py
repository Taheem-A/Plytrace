"""Native, digest-pinned engine. All analysis callers supply a replayed game."""

import hashlib
import os
from functools import lru_cache
from pathlib import Path

import chess
import chess.engine

from . import policy, uci
from .db import SHA, VERSION, Settings, load


@lru_cache(maxsize=16)
def file_hash(path, stat):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fingerprint(path):
    stat = path.stat()
    return file_hash(path, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino))


def verify(path: str):
    p = Path(path)
    if (
        not p.is_absolute()
        or str(p).startswith(("\\\\", "//"))
        or ".." in p.parts
        or any(ord(ch) < 32 for ch in path)
        or ":" in path[len(p.drive) :]
        or any(part.is_symlink() or part.is_junction() for part in [p, *p.parents])
        or (os.name == "nt" and p.suffix.lower() != ".exe")
    ):
        raise ValueError("Choose an absolute local Stockfish executable")
    if not p.is_file():
        raise ValueError("Stockfish missing. Run setup or select a verified engine in Settings.")
    sha = fingerprint(p)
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
    if min(w, d, l) < 0:
        return None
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
        "seldepth": info.get("seldepth"),
        "tbhits": info.get("tbhits", 0),
        "boundType": "lower" if info.get("lowerbound") else "upper" if info.get("upperbound") else None,
        "terminal": outcome.termination.name if outcome else None,
        "nodes": info.get("nodes"),
        "seconds": info.get("time"),
        "nps": info.get("nps"),
        "pv": [m.uci() for m in moves],
        "san": san,
        "facts": facts,
    }


class Engine:
    def __init__(self, s: Settings, tables=None):
        sha = verify(s.engine)
        self.proc = chess.engine.SimpleEngine.popen_uci([s.engine], timeout=30)
        try:
            opts = self.proc.options
            name = self.proc.id.get("name", "")
            if not name.startswith("Stockfish") or not all(
                k in opts for k in ("Threads", "Hash", "MultiPV", "EvalFile", "UCI_ShowWDL")
            ):
                raise ValueError("Stockfish with native WDL and NNUE required")
            options: dict = {"Threads": s.threads, "Hash": s.hash, "UCI_ShowWDL": True}
            self.interrupt = self.progress = None
            self.seconds = 0
            supported = all(k in opts for k in ("SyzygyPath", "Syzygy50MoveRule", "SyzygyProbeLimit"))
            if tables and supported:
                options.update(
                    SyzygyPath=s.syzygy,
                    Syzygy50MoveRule=True,
                    SyzygyProbeLimit=min(tables["pieces"], opts["SyzygyProbeLimit"].max or 7),
                )
            for key in ("Threads", "Hash"):
                opts[key].parse(options[key])
            self.proc.configure(options)
            sample = self.search(chess.Board(), 10000)[0]
            if not sample["wdl"]:
                raise ValueError("No native WDL from engine")
            self.meta = {
                "name": name,
                "syzygySupported": supported,
                "tablebase": tables,
                "bounds": {
                    k: [opts[k].min, opts[k].max]
                    for k in ("Hash", "Threads", "MultiPV", "SyzygyProbeLimit")
                    if k in opts
                },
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
            self.seconds = s.timeCap
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            self.proc.timeout = 2
            self.proc.quit()
        except (chess.engine.EngineError, TimeoutError, OSError, RuntimeError):
            return
        finally:
            self.proc.close()

    def search(self, b, nodes, move=None, count=1):
        current, exact, best, effort = uci.search(
            self.proc, b, nodes, move, count, self.seconds, self.interrupt, self.progress
        )
        lines = []
        for k, info in sorted(current.items()):
            result = {**line(b, info, nodes), **effort, "requestedPV": count}
            if k == 1 and info["pv"][0] != best:
                result["bestMismatch"] = True
            recent = exact.get(k, [])
            if (
                result["bound"]
                and recent
                and recent[-1]["pv"][0] == info["pv"][0]
                and (k != 1 or best == info["pv"][0])
            ):
                result["completedIteration"] = line(b, recent[-1], nodes)
            if len(recent) > 1:
                prior = line(b, recent[-2], nodes)
                result["previous"] = {
                    "move": prior["pv"][0],
                    **{key: prior[key] for key in ("e", "mate", "depth", "nodes", "cp")},
                }
            if result["stop"] == "early" and result["mate"] is not None:
                result["stop"] = "engine mate"
            lines.append(result)
        return lines


def completed(report, minimum):
    """Only consider a completed iteration from the refined, same-root search."""
    previous = report.get("completedIteration")
    if not previous or (previous["nodes"] or 0) < minimum or previous["mate"] != report["mate"]:
        return report
    if previous["e"] is None or report["e"] is None or abs(previous["e"] - report["e"]) > 0.03:
        return report
    return {
        **{k: v for k, v in report.items() if k != "completedIteration"},
        **previous,
        "interruptedBound": {k: v for k, v in report.items() if k != "completedIteration"},
    }


THRESHOLDS = [0.02, 0.05, 0.12, 0.25]


def label(loss):
    for t, name in zip(THRESHOLDS, ["Close", "Playable", "Slip", "Error"]):
        if loss <= t:
            return name
    return "Critical"


def compare(engine, b, uci, nodes, plan=None, focused=False):
    move = b.parse_uci(uci)
    legal = b.legal_moves.count()
    searches: list[dict] = []
    alts: list[dict]
    adaptive = bool(plan and plan["adaptive"])
    panels = []
    total = 0
    duration = 0.0

    def run(board, limit, m=None, count=1):
        nonlocal total, duration
        lines = engine.search(board, limit, m, count)
        first = lines[0]
        total += first.get("actualNodes", first.get("nodes", 0)) or 0
        duration += first.get("elapsed", first.get("seconds", 0)) or 0
        return lines

    def pair(limit):
        best = run(b, limit)[0]
        played = best if best["pv"][0] == uci else run(b, limit, move)[0]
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
        record = {
            "best": best,
            "played": played,
            "delta": diff,
            "invalid": bad,
            "events": events,
            "limit": limit,
            "reused": best is played,
        }
        record["reasons"] = policy.triggers(record, searches[-1] if searches else None)
        searches.append(record)
        return best, played, diff, bad, events

    limits = [nodes]
    if adaptive:
        limits += [plan["follow"], plan["cap"]]
    else:
        limits.append(min(5000000, round(nodes * 10 / 3)))
    limits = list(dict.fromkeys(limits))
    defenses = []
    unresolved = []
    for stage, limit in enumerate(limits):
        best, played, diff, bad, events = pair(limit)
        reasons = searches[-1]["reasons"]
        if focused and stage == 0 and adaptive:
            reasons.append("focused recheck")
        if not adaptive and diff is not None and any(abs(diff - t) <= 0.003 for t in THRESHOLDS):
            reasons.append("legacy boundary")
        if not adaptive and "iteration changed" in reasons:
            reasons.remove("iteration changed")
        if not adaptive and "sign change" in reasons:
            reasons.remove("sign change")
        last = stage == len(limits) - 1
        unresolved = [
            x
            for x in reasons
            if x
            in (
                "bound or missing WDL",
                "time cap",
                "under target",
                "bestmove disagrees with PV",
                "inconsistent comparison",
                "unequal effective work",
            )
        ]
        if adaptive:
            if stage and "pair changed" in reasons:
                unresolved.append("pair changed")
            if "iteration changed" in reasons:
                unresolved.append("iteration changed")
        elif stage and not bad and not searches[0]["invalid"]:
            old = searches[0]["delta"]
            if abs(old - diff) > 0.08 and (
                label(old) != label(diff) or policy.band(old) != policy.band(diff)
            ):
                unresolved.append("pair changed")
        if "time cap" in reasons:
            alts = []
            break
        if not last and (
            stage == 0 and reasons or unresolved or (stage and (events or (diff or 0) >= 0.2))
        ):
            continue
        alts = []
        fork = not bad and checking_fork(b, best["pv"])
        if legal > 1 and (events or fork or (diff or 0) > 0.05 or nodes >= 1000000):
            budget = plan["panel"] if plan else min(limits[-1], 1000000)
            if adaptive and stage:
                budget = min(limit, budget * 2)
            alts = run(b, budget, count=min(legal, 3))
            panels.append({"target": budget, "lines": alts})
            if adaptive and len(alts) >= 2:
                viable = [a for a in alts if not policy.unreliable(a)]
                if len(viable) == len(alts):
                    if (
                        alts[0]["pv"][0] != best["pv"][0]
                        and best["e"] is not None
                        and abs(alts[0]["e"] - best["e"]) > 0.08
                    ):
                        reasons.append("candidate contradiction")
                        unresolved.append("candidate contradiction")
                    if abs(alts[0]["e"] - alts[1]["e"] - 0.18) <= 0.03:
                        reasons.append("candidate gap")
                if not last and (unresolved or stage == 0 and "candidate gap" in reasons):
                    continue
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
                defenses = run(after, budget, count=count)
        break
    bad = bad or bool(unresolved)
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
    events = [] if bad else list(events)
    if not bad and checking_fork(b, best["pv"]):
        events.append("Checking knight fork in preferred line")
    cp = None if bad or None in (best["cp"], played["cp"]) else max(0, best["cp"] - played["cp"])
    return {
        "best": best,
        "played": played,
        "schema": policy.SCHEMA,
        "policy": plan,
        "panels": panels,
        "work": {"nodes": total, "seconds": round(duration, 4)},
        "confidence": "unresolved" if bad else "rechecked" if len(searches) > 1 else "single pass",
        "unresolved": unresolved,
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
