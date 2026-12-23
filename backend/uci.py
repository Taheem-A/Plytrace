"""Common local UCI monitoring. Time spent doing useful work is not a stall."""

import threading
import time
from contextlib import contextmanager, suppress

import chess.engine


class Interrupted(Exception):
    pass


def reason(seconds, age, idle, signal):
    if signal:
        return signal
    if seconds and age >= seconds:
        return "time cap"
    if idle > 120:
        return "stalled"
    return None


@contextmanager
def managed_stream(proc, *args, **kwargs):
    stream = proc.analysis(*args, **kwargs)
    try:
        yield stream
    finally:
        # SimpleAnalysisResult.__exit__ can mask the monitor's reason after forced shutdown.
        with suppress(chess.engine.EngineTerminatedError, RuntimeError):
            stream.stop()


def search(proc, b, nodes, move=None, count=1, seconds=0, interrupt=None, progress=None):
    start = last = time.monotonic()
    stopped = threading.Event()
    cause = None
    metric = 0
    current = {}
    completed: dict[int, list] = {}
    # Use raw info events: aggregated dictionaries can retain old bound flags.
    with managed_stream(
        proc,
        b,
        chess.engine.Limit(nodes=nodes),
        game=object(),
        root_moves=[move] if move else None,
        multipv=count if "MultiPV" in proc.options else None,
    ) as stream:

        def watch():
            nonlocal cause
            while not stopped.wait(0.2):
                now = time.monotonic()
                try:
                    signal = interrupt() if interrupt else None
                except Exception:  # noqa: BLE001 - control unavailable, stop safely
                    signal = "control unavailable"
                cause = reason(seconds, now - start, now - last, signal)
                if cause:
                    try:
                        with suppress(chess.engine.EngineTerminatedError, RuntimeError):
                            stream.stop()
                    finally:
                        if not stopped.wait(4):
                            proc.close()
                    return

        t = threading.Thread(target=watch, daemon=True)
        t.start()
        try:
            for info in stream:
                if info.get("nodes", 0) > metric:
                    metric = info["nodes"]
                    last = time.monotonic()
                if progress and info.get("nodes"):
                    progress(
                        {
                            k: info[k]
                            for k in ("nodes", "depth", "seldepth", "time", "nps", "tbhits")
                            if k in info
                        }
                    )
                if info.get("pv") and "score" in info:
                    k = info.get("multipv", 1)
                    current[k] = info
                    if not (info.get("upperbound") or info.get("lowerbound")):
                        recent = completed.setdefault(k, [])
                        if recent and recent[-1].get("depth") == info.get("depth"):
                            recent.pop()
                        recent.append(info)
                        del recent[:-2]
            best = stream.wait().move
        finally:
            stopped.set()
            t.join(0.5)
            if cause == "stalled":
                raise TimeoutError("No UCI node progress for 120 seconds")
            if cause and cause != "time cap":
                raise Interrupted(cause)
    if not best or not b.is_legal(best) or 1 not in current:
        raise ValueError(cause or "No legal scored root line")
    if move and (best != move or current[1]["pv"][0] != move):
        raise ValueError("Restricted root ignored")
    return (
        current,
        completed,
        best,
        {
            "actualNodes": metric,
            "elapsed": round(time.monotonic() - start, 4),
            "stop": cause or ("target" if metric >= nodes else "early"),
        },
    )
