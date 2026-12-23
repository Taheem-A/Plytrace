"""Search ceilings apply separately to each independent invocation, including MultiPV."""

VERSION = "sf-2.0"
SCHEMA = "2.0"
BANDS = (0.02, 0.05, 0.10, 0.20)


def policy(s):
    n = s.nodes
    legacy = s.preset in ("Standard", "Deep", "Preview")
    refine, cap, panel = {
        "Quality": (30000000, 50000000, 5000000),
        "Exhaustive": (50000000, 100000000, 10000000),
        "Custom": (s.customCap, s.customCap, min(s.customCap, max(n, 1000000))),
    }.get(s.preset, (min(5000000, round(n * 10 / 3)),) * 2 + (min(1000000, round(n * 10 / 3)),))
    return {
        "version": VERSION,
        "profile": ("legacy-" if legacy else "adaptive-") + s.preset.lower(),
        "base": n,
        "follow": refine,
        "cap": cap,
        "panel": panel,
        "seconds": s.timeCap,
        "adaptive": not legacy,
    }


def band(loss):
    return sum(loss > x for x in BANDS)


def unreliable(l):
    if l.get("stop") == "time cap":
        return "time cap"
    if l["bound"] or l.get("e") is None:
        return "bound or missing WDL"
    if l.get("bestMismatch"):
        return "bestmove disagrees with PV"
    if l.get("stop") == "early" and not l.get("mate"):
        return "under target"
    return None


def mismatch(a, b):
    if a.get("mate") or b.get("mate"):
        return False
    x, y = [v.get("nodes") or v.get("actualNodes") for v in (a, b)]
    return bool(x and y and min(x, y) < 0.80 * max(x, y))


def triggers(pair, previous=None):
    a, p = pair["best"], pair["played"]
    reasons = [r for r in (unreliable(a), unreliable(p)) if r]
    if mismatch(a, p):
        reasons.append("unequal effective work")
    if pair["invalid"]:
        reasons.append("inconsistent comparison")
    if pair["events"]:
        reasons.append("mate transition")
    loss = pair["delta"]
    if loss is not None:
        if loss >= 0.20:
            reasons.append("large loss")
        if any(abs(loss - t) <= 0.0030001 for t in BANDS):
            reasons.append("classification boundary")
    if a.get("cp") is not None and p.get("cp") is not None and a["cp"] * p["cp"] < 0:
        reasons.append("sign change")
    for v in (a, p):
        prior = v.get("previous")
        if prior and (
            v["pv"][0] != prior["move"] or direction(v) != direction(prior) or distance(v, prior) > 0.08
        ):
            reasons.append("iteration changed")
    if previous and unstable(pair, previous):
        reasons.append("pair changed")
    return sorted(set(reasons))


def direction(l):
    return ((l.get("mate") or 0) > 0) - ((l.get("mate") or 0) < 0)


def distance(a, b):
    if None in (a["e"], b["e"]):
        return 1
    return abs(a["e"] - b["e"])


def unstable(pair, previous):
    if previous["invalid"] or pair["invalid"]:
        return False
    return (
        pair["best"]["pv"][0] != previous["best"]["pv"][0]
        or any(
            direction(pair[k]) != direction(previous[k]) or distance(pair[k], previous[k]) > 0.08
            for k in ("best", "played")
        )
        or abs(pair["delta"] - previous["delta"]) > 0.08
    )
