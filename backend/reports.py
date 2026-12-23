import io
from collections import Counter, defaultdict
from statistics import mean

import chess.pgn
from pydantic import Field

from .classify import CLASSIFIER, interpreted
from .db import VERSION, Model, load, rows, settings


class Filters(Model):
    recent: bool = False
    profile: str = ""
    q: str = Field(default="", max_length=150)
    pool: str = ""
    side: str = ""
    outcome: str = ""
    rated: str = ""
    since: str = ""
    until: str = ""
    status: str = ""
    opening: str = ""
    sort: str = "Latest"
    page: int = Field(default=0, ge=0, le=100000)


def selection(owner, f, personal=False):
    where = ["g.owner=?"]
    args = [owner]
    if personal:
        where.append("side is not null")
    for k in ("pool", "side", "outcome", "rated", "opening"):
        v = getattr(f, k)
        if v:
            where.append(f"g.{k}=?")
            args.append(v)
    if f.profile == "Legacy":
        where.append("j.id is not null and json_extract(j.config,'$.policy') is null")
    elif f.profile:
        where.append(
            "json_extract(j.config,'$.policy') is not null and json_extract(j.config,'$.settings.preset')=?"
        )
        args.append(f.profile)
    if f.since:
        where.append("date>=?")
        args.append(f.since)
    if f.until:
        where.append("date<=?")
        args.append(f.until)
    if f.q:
        where.append("instr(lower(opponent||' '||opening),lower(?))>0")
        args.append(f.q)
    if f.status in ("Reviewed", "Unreviewed"):
        where.append("reviewed=?")
        args.append(int(f.status == "Reviewed"))
    elif f.status:
        where.append("coalesce(j.status,'new')=?")
        args.append(f.status)
    return " from games g left join jobs j on g.active=j.id where " + " and ".join(where), args


SUMMARY = """g.id,g.opponent,g.opening,g.white,g.black,g.wr,g.br,g.control,g.pool,g.side,g.outcome,g.result,g.reason,g.date,g.ended,g.total,g.rated,g.reviewed,g.source,g.active,coalesce(j.status,'new') status,j.done,json_extract(j.config,'$.settings.preset') preset,(select state from enrollment e where e.game=g.id) enrollment,(select q.status from jobs q join enrollment e on e.requested=q.id where e.game=g.id and q.id is not g.active) upgrade"""


def library(c, f):
    sql, args = selection(settings(c).owner, f)
    order = {
        "Oldest": "g.date,g.ended,g.id",
        "Opponent": "opponent,g.date desc",
        "Opening": "opening,g.date desc",
        "Length": "g.total desc",
        "Result": "outcome,g.date desc",
    }.get(f.sort, "g.date desc,g.ended desc,g.id desc")
    return {
        "total": c.execute("select count(*)" + sql, args).fetchone()[0],
        "games": rows(
            c,
            "select " + SUMMARY + sql + " order by " + order + " limit 30 offset ?",
            *args,
            f.page * 30,
        ),
    }


def summary(scores, total):
    good = [s for s in scores if s["loss"] is not None and s["label"] != "Forced"]
    cp = [s["cpLoss"] for s in good if s["cpLoss"] is not None]
    avg = mean(s["loss"] for s in good) if good else None
    return {
        "quality": round(100 * (1 - avg), 2) if avg is not None else None,
        "loss": avg,
        "cp": mean(cp) if cp else None,
        "cpCount": len(cp),
        "n": len(good),
        "total": total,
        "covered": len(scores),
        "labels": Counter(s["label"] for s in scores),
        "version": CLASSIFIER,
    }


def progress(c, g):
    reviews = rows(
        c,
        """select id,status,done,total,error,delivered,stop_reason,json_extract(config,'$.settings.preset') preset,json_extract(config,'$.policy.version') policy,json_extract(config,'$.nodes') nodes from jobs where game=? and revision=? and kind='review' order by id desc""",
        g["id"],
        g["revision"],
    )
    row = c.execute("select state,requested,problem from enrollment where game=?", (g["id"],)).fetchone()
    return {
        "active": g["active"],
        "revision": g["revision"],
        "reviews": reviews,
        "verifications": rows(
            c,
            """select id,target,json_extract(config,'$.primary') source from jobs where game=? and revision=? and kind='lc0' and status='completed' order by id desc""",
            g["id"],
            g["revision"],
        ),
        "enrollment": dict(row) if row else None,
    }


def detail(c, g):
    ps = load(g.pop("plies"))
    g.pop("headers")
    scores = {}
    cfg = None
    if g["active"]:
        j = c.execute("select * from jobs where id=?", (g["active"],)).fetchone()
        cfg = load(j["config"])
        g.update(status=j["status"], done=j["done"], error=j["error"])
        scores = interpreted(c, g, ps, cfg)
    stats = {}
    for side in ("white", "black"):
        indices = [i for i, p in enumerate(ps) if p["side"] == side]
        stats[side] = summary([scores[i] for i in indices if i in scores], len(indices))
    return dict(**g, plies=ps, scores=scores, stats=stats, config=cfg)


def annotated(c, g):
    d = detail(c, g)
    pg = chess.pgn.read_game(io.StringIO(d["raw"]))
    if not pg:
        raise ValueError("Invalid stored PGN")
    cfg = d["config"]
    if cfg and "engine" in cfg:
        meta = cfg["engine"]
        pg.headers["Annotator"] = (
            f"Plytrace {cfg['version']} / {cfg['settings']['preset']} {cfg.get('policy', {}).get('version', 'legacy')} / {meta['name']} / {cfg['nodes']} nodes / {meta['sha']}"
        )
    for i, node in enumerate(list(pg.mainline())):
        r = d["scores"].get(i)
        if not r:
            continue
        line = r["played"]
        score = (
            f"mate {line['mate']}"
            if line["mate"] is not None
            else f"{line['cp']} cp"
            if line["cp"] is not None
            else "unavailable"
        )
        loss = "unavailable" if r["loss"] is None else f"{r['loss']:.4f}"
        if line["bound"]:
            score = "bound " + score
        node.comments.append(
            f"Plytrace v{r['classifier']} {r['label']}. Mover {score}. Loss {loss}. Best {r['best']['san'][0]}. {' '.join(r['tags'])}"
        )
        if r.get("work"):
            tb = r.get("tablebase", {})
            node.comments.append(
                f"{r['confidence']} · {r['work']['nodes']} searched · {tb.get('hits', 0)} table hits"
            )
            if tb.get("manifest"):
                node.comments.append("Syzygy " + tb["manifest"]["sha"])
            if tb.get("root"):
                node.comments.append(
                    f"Root WDL {tb['root']['wdl']} DTZ {tb['root']['dtz']} · "
                    + ", ".join(f"{u} mover WDL {v['moverWdl']}" for u, v in tb["successors"].items())
                )
        if r["best"]["pv"][0] != node.move.uci():
            node.parent.add_line([chess.Move.from_uci(m) for m in r["best"]["pv"]])
    return str(pg) + "\n"


def analytics(c, f):
    owner = settings(c).owner
    sql, args = selection(owner, f, True)
    all_scores = []
    total = unscored = unreviewed = 0
    outcomes: Counter[str] = Counter()
    patterns = defaultdict(list)
    phase = defaultdict(list)
    pressure = defaultdict(list)
    groups = defaultdict(list)
    timeline = []
    examples = []
    rivals = []
    profiles: Counter[str] = Counter()
    if f.recent:
        sql += " and g.id in (select id from games where owner=? and side is not null order by date desc,ended desc,id desc limit 10)"
        args.append(owner)
    for g in c.execute(
        "select " + SUMMARY + ",g.plies,j.config" + sql + " order by g.date,g.ended,g.id", args
    ):
        white = g["side"] == "white"
        rival = g["br" if white else "wr"]
        if rival:
            rivals.append(rival)
        outcomes[g["outcome"]] += 1
        unreviewed += not g["reviewed"]
        ps = load(g["plies"])
        mine = [i for i, p in enumerate(ps) if p["side"] == g["side"]]
        total += len(mine)
        scored = []
        mates = 0
        if g["config"] and load(g["config"])["version"] == VERSION:
            cfg = load(g["config"])
            profiles[
                f"{cfg['settings']['preset']} {cfg.get('policy', {}).get('version', 'legacy')} · {cfg['sha'][:8]} · {cfg['nodes']:,} nodes"
            ] += 1
            for i, r in interpreted(c, g, ps, cfg).items():
                p = ps[i]
                if p["side"] != g["side"]:
                    continue
                scored.append({k: r[k] for k in ("label", "loss", "cpLoss")})
                if r["loss"] is None or r["label"] == "Forced":
                    continue
                bad = r["loss"] > 0.05
                phase[p["phase"]].append(r["loss"])
                if p["clock"] is not None and g["pool"] != "daily":
                    pressure["≤30 s" if p["clock"] <= 30 else ">30 s"].append(bad)
                ref = {
                    "game": g["id"],
                    "ply": i,
                    "move": p["num"] + p["san"],
                    "opponent": g["opponent"],
                    "loss": r["loss"],
                    "tags": r["tags"],
                    "label": r["label"],
                    "date": g["date"],
                }
                for tag in r["tags"]:
                    patterns[tag].append(ref)
                mate = any("mate" in x for x in r["tags"])
                mates += mate
                if bad or mate:
                    examples.append(ref)
                    patterns[p["history"]].append(ref)
        all_scores.extend(scored)
        s = summary(scored, len(mine))
        unscored += not s["n"]
        timeline.append(
            {
                "game": g["id"],
                "date": g["date"],
                "opponent": g["opponent"],
                "rating": g["wr" if white else "br"],
                "quality": s["quality"],
                "n": s["n"],
                "loss": s["loss"],
                "blunders": s["labels"]["Blunder"],
                "mates": mates,
            }
        )
        groups[g["opening"]].append((g["outcome"], scored, len(mine)))
    openings = []
    for name, group in groups.items():
        openings.append(
            {
                "name": name,
                "n": len(group),
                "outcomes": Counter(g[0] for g in group),
                "stats": summary([s for g in group for s in g[1]], sum(g[2] for g in group)),
            }
        )
    snapshot = c.execute(
        "select data from snapshots where owner=? and kind='stats' order by at desc limit 1", (owner,)
    ).fetchone()
    current = load(snapshot[0]).get("chess_" + f.pool, {}) if snapshot else {}
    return {
        "outcomes": outcomes,
        "unscored": unscored,
        "unreviewed": unreviewed,
        "current": current.get("last", {}).get("rating")
        if isinstance(current, dict) and isinstance(current.get("last"), dict)
        else None,
        "rival": round(mean(rivals)) if rivals else None,
        "rivals": len(rivals),
        "stats": summary(all_scores, total),
        "profiles": profiles,
        "timeline": timeline,
        "openings": sorted(openings, key=lambda o: -o["n"]),
        "patterns": [
            {
                "name": k if len(k) != 64 else "Repeated position · " + v[0]["move"],
                "n": len(v),
                "examples": v[:10],
            }
            for k, v in patterns.items()
            if len(k) != 64 or len(v) > 1
        ],
        "examples": sorted(
            examples, key=lambda x: -(x["loss"] + int(any("mate" in t for t in x["tags"])))
        )[:20],
        "phase": {k: [len(v), mean(v)] for k, v in phase.items()},
        "pressure": {k: [len(v), sum(v)] for k, v in pressure.items()},
    }
