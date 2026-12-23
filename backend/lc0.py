"""Independent verification. Never feeds classification or training."""

import chess.engine

from . import gpu, resources, uci
from .engine import evidence, expectation

VERSION = "lc0-1"


def config(s, primary, branch):
    pin = resources.neural(s)
    if pin["state"] != "configured":
        raise ValueError("Lc0 · " + pin["state"])
    return {
        "version": "1.0",
        "schema": "2.0",
        "adapter": VERSION,
        "pin": pin,
        "primary": primary,
        "branch": branch,
        "settings": s.model_dump(include={"lc0", "weights", "backend", "visits", "lcSeconds"}),
        "nodes": s.visits,
    }


class Adapter:
    def __init__(self, s, pin, inspect_only=False):
        if resources.neural(s) != pin or pin["state"] not in ("configured", "select backend"):
            raise ValueError("Lc0 resources changed or untrusted")
        self.proc = chess.engine.SimpleEngine.popen_uci([s.lc0], timeout=30)
        self.monitor = gpu.Monitor(self.proc.transport.get_pid())
        self.s = s
        self.progress = self.interrupt = None
        try:
            opts = self.proc.options
            name = self.proc.id.get("name", "")
            if not any(t in name.lower() for t in ("lc0", "leela chess zero")) or not all(
                k in opts for k in ("Backend", "WeightsFile")
            ):
                raise ValueError("Incompatible Lc0 handshake")
            choices = opts["Backend"].var or []
            self.meta = {
                "name": name,
                "choices": choices,
                "pin": pin,
                "state": "select backend",
                "device": "backend default",
                "gpuVerified": False,
                "devices": {k: o.default for k, o in opts.items() if "device" in k.lower()},
            }
            if s.backend not in choices:
                if s.backend:
                    self.meta["state"] = "incompatible backend"
                if inspect_only:
                    return
                raise ValueError("Incompatible backend. Inspect available choices in Settings.")
            options: dict = {"WeightsFile": s.weights, "Backend": s.backend}
            if "UCI_ShowWDL" in opts:
                options["UCI_ShowWDL"] = True
            self.proc.configure(options)
            self.proc.ping()
            cpu = s.backend.lower().startswith(("blas", "eigen", "dnnl", "onednn", "cpu"))
            self.meta.update(
                options=options, state="CPU fallback" if cpu else "available · GPU unverified"
            )
        except BaseException:
            self.close()
            raise

    def close(self):
        self.monitor.close()
        self.proc.close()

    def search(self, b, nodes, move=None, count=1):
        try:
            current, _, best, effort = uci.search(
                self.proc, b, nodes, move, 1, self.s.lcSeconds, self.interrupt, self.progress
            )
        except ValueError as exc:
            if move and "Restricted root" in str(exc):
                return [{"unsupported": True}]
            raise
        activity = self.monitor.sample()
        if activity and self.meta["state"] != "CPU fallback":
            self.meta.update(state="GPU compute observed", gpuVerified=True, device=activity)
        info = current[1]
        san, _ = evidence(b, info["pv"])
        native = info["wdl"].pov(b.turn) if info.get("wdl") else None
        wdl = [native.wins, native.draws, native.losses] if native else None
        return [
            {
                **effort,
                "visits": effort["actualNodes"],
                "limit": nodes,
                "depth": info.get("depth"),
                "pv": [m.uci() for m in info["pv"][: len(san)]],
                "san": san,
                "wdl": wdl,
                "mate": info["score"].pov(b.turn).mate(),
                "e": expectation(wdl) if wdl else None,
                "bound": bool(info.get("upperbound") or info.get("lowerbound") or best != info["pv"][0]),
            }
        ]


def compare(engine, b, move, nodes, primary):
    best = engine.search(b, nodes)[0]
    reuse = best["pv"][0] == move
    played = best if reuse else engine.search(b, nodes, b.parse_uci(move))[0]
    notes = []
    if best["pv"][0] != primary["best"]["pv"][0]:
        notes.append("Different preferred moves · both may be strong")
    limit = None
    loss = None
    if played.get("unsupported"):
        limit = "Restricted root unavailable"
        played = None
    elif any(r["e"] is None for r in (best, played)):
        limit = "Native WDL unavailable"
    elif any(r["bound"] or r["stop"] != "target" for r in (best, played)):
        limit = "Bound or incomplete visits"
    elif played["e"] > best["e"] + 0.002:
        limit = "Reversed comparison"
    else:
        loss = max(0, round(best["e"] - played["e"], 6))
        if primary["loss"] is not None and abs(primary["loss"] - loss) >= 0.10:
            notes.append("Loss estimates differ by at least 10 points")
        if any(
            ((a.get("mate") or 0) > 0, (a.get("mate") or 0) < 0)
            != ((r.get("mate") or 0) > 0, (r.get("mate") or 0) < 0)
            for a, r in [(best, primary["best"]), (played, primary["played"])]
        ):
            notes.append("Mate signals differ")
    return {
        "preferred": best,
        "restricted": played,
        "reused": reuse,
        "nativeLoss": loss,
        "notes": notes,
        "limitation": limit,
        "adapter": VERSION,
    }
