"""Optional, explicitly trusted local resources. No download or discovery outside configured paths."""

import os
from functools import lru_cache
from pathlib import Path

import chess
import chess.syzygy

from .db import digest
from .engine import fingerprint


def local(raw, directory=False):
    p = Path(raw)
    if (
        not p.is_absolute()
        or raw.startswith(("//", "\\"))
        or ".." in p.parts
        or any(ord(ch) < 32 for ch in raw)
        or ";" in raw
        or ":" in raw[len(p.drive) :]
    ):
        raise ValueError("Use an absolute local path")
    if any(part.is_symlink() or part.is_junction() for part in [p, *p.parents]):
        raise ValueError("Linked resource paths are not supported")
    if not (p.is_dir() if directory else p.is_file()):
        raise FileNotFoundError("Missing local resource")
    return p


@lru_cache(maxsize=4)
def manifest(files):
    entries = []
    for path, *_ in files:
        with path.open("rb") as f:
            if (
                f.read(4) != (chess.Board.tbw_magic if path.suffix == ".rtbw" else chess.Board.tbz_magic)
                or path.stat().st_size % 64 != 16
            ):
                raise ValueError("Invalid Syzygy header or size")
        entries.append([path.name, fingerprint(path)])
    return digest(entries)


def tables(raw):
    if not raw:
        return {"state": "disabled"}
    try:
        path = local(raw, True)
        files = []
        for p in sorted(path.iterdir()):
            if p.suffix.lower() not in (".rtbw", ".rtbz"):
                continue
            local(str(p))
            if not chess.syzygy.is_tablename(p.stem) or p.suffix != p.suffix.lower():
                raise ValueError("Invalid table name")
            st = p.stat()
            files.append((p, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino))
        if not files:
            return {"state": "missing"}
        sha = manifest(tuple(files))
        wdl = [p for p, *_ in files if p.suffix == ".rtbw"]
        return {
            "state": "limited"
            if not wdl
            else "available"
            if sha == os.getenv("PLYTRACE_SYZYGY_SHA256", "").lower()
            else "untrusted",
            "sha": sha,
            "wdl": len(wdl),
            "dtz": len(files) - len(wdl),
            "pieces": max([len(p.stem) - 1 for p in wdl], default=0),
        }
    except (ValueError, OSError) as exc:
        return {"state": "unavailable", "error": str(exc)[:160]}


def pin(s):
    info = tables(s.syzygy)
    return info if info["state"] == "available" else None


def probe(tb, b):
    outcome = b.outcome()
    if outcome:
        return {
            "wdl": 0 if outcome.winner is None else (2 if b.turn == outcome.winner else -2),
            "terminal": outcome.termination.name,
        }
    if (
        b.castling_rights
        or b.is_repetition(2)
        or b.can_claim_draw()
        or (b.halfmove_clock > 1 and b.move_stack)
    ):
        raise ValueError("Castling, claim or reversible history")
    w = tb.probe_wdl(b)
    d = tb.probe_dtz(b)
    if (
        w not in (-2, -1, 0, 1, 2)
        or ((d > 0) - (d < 0)) != ((w > 0) - (w < 0))
        or (w and (abs(d) > 100) != (abs(w) == 1))
    ):
        raise ValueError("Inconsistent DTZ")
    if abs(w) == 2 and b.halfmove_clock + abs(d) + 1 >= 100:
        raise ValueError("Near fifty-move boundary")
    return {
        "wdl": w,
        "dtz": d,
        "halfmove": b.halfmove_clock,
        "rule": "cursed win" if w == 1 else "blessed loss" if w == -1 else "ordinary",
    }


def confirm(tb, b, moves):
    if b.halfmove_clock or b.is_game_over() or b.castling_rights:
        raise ValueError("Root requires fresh zeroing context")
    root = probe(tb, b)
    replies = {}
    for u in set(moves):
        after = b.copy()
        after.push_uci(u)
        r = probe(tb, after)
        replies[u] = {**r, "moverWdl": -r["wdl"]}
        if -r["wdl"] > root["wdl"]:
            raise ValueError("Inconsistent root outcome")
    return {"state": "confirmed", "root": root, "successors": replies}


def supplement(path, identity, b, result):
    hits = sum(
        l.get("tbhits", 0)
        for item in result["searches"]
        for l in ([item["best"]] if item["reused"] else [item["best"], item["played"]])
    )
    evidence = {"hits": hits, "state": "engine hits" if hits else "search", "manifest": identity}
    if identity and len(b.piece_map()) <= identity["pieces"]:
        try:
            with chess.syzygy.open_tablebase(path) as tb:
                evidence.update(confirm(tb, b, [result[k]["pv"][0] for k in ("best", "played")]))
        except Exception as exc:  # noqa: BLE001 - optional local data must not invalidate primary search
            evidence["limit"] = str(exc)[:180]
    return evidence


def neural(s):
    if not (s.lc0 or s.weights):
        return {"state": "disabled"}
    result = {"state": "missing executable", "backend": s.backend}
    for name, raw, var in [
        ("binary", s.lc0, "PLYTRACE_LC0_SHA256"),
        ("network", s.weights, "PLYTRACE_WEIGHTS_SHA256"),
    ]:
        result["state"] = "missing executable" if name == "binary" else "missing weights"
        if not raw:
            return result
        try:
            p = local(raw)
            if name == "binary" and os.name == "nt" and p.suffix.lower() != ".exe":
                raise ValueError("Expected local executable")
            sha = fingerprint(p)
            if sha != os.getenv(var, "").lower():
                return {"state": "untrusted " + name}
            result[name] = sha
        except (ValueError, OSError) as exc:
            return {**result, "error": str(exc)[:160]}
    return {**result, "state": "configured" if s.backend else "select backend"}
