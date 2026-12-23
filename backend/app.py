import re
import sqlite3
import tempfile
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from filelock import FileLock
from pydantic import Field
from starlette.background import BackgroundTask

from . import coverage, ingest, jobs, lc0, policy, reports, resources, study, sync, training
from . import db as store
from .classify import classify
from .db import CPU, MEM, ROOT, Model, Settings, db, dump, game, load, now, one, rows, settings
from .engine import verify

worker: jobs.Worker
scheduler: sync.Scheduler


@asynccontextmanager
async def lifespan(app):
    global worker, scheduler
    store.HOME.mkdir(parents=True, exist_ok=True)
    with FileLock(store.HOME / "instance.lock", timeout=0):
        store.init()
        worker = jobs.Worker()
        scheduler = sync.Scheduler()
        worker.thread.start()
        scheduler.thread.start()
        try:
            yield
        finally:
            scheduler.stop.set()
            scheduler.trigger.set()
            worker.shutdown()
            scheduler.thread.join(2)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local(request: Request, call_next):
    h = request.headers
    host = h.get("host", "")
    if (
        not re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d{1,5})?", host)
        or h.get("origin", "http://" + host) != "http://" + host
        or h.get("sec-fetch-site", "") in ("cross-site", "same-site")
    ):
        return Response(status_code=403)
    if request.method not in ("GET", "HEAD"):
        if h.get("x-plytrace") != "1" or not h.get("content-type", "").startswith("application/json"):
            return Response(status_code=403)
        if (
            h.get("transfer-encoding")
            or not h.get("content-length", "").isdigit()
            or int(h["content-length"]) > 6000000
        ):
            return Response(status_code=413)
    response = await call_next(request)
    response.headers.update(
        {
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        }
    )
    return response


@app.exception_handler(ValueError)
def invalid(request, exc):
    return JSONResponse({"detail": str(exc)[:300]}, 400)


@app.exception_handler(OSError)
def unavailable(request, exc):
    return JSONResponse({"detail": "Local file or engine unavailable. Check Settings."}, 503)


@app.get("/api/status")
def status(page: int = 0):
    with db() as c:
        s = settings(c)
        q = rows(
            c,
            """select j.id,j.kind,j.game,j.status,j.done,j.total,j.elapsed,j.error,j.priority,j.delivered,j.stop_reason,json_extract(j.config,'$.settings.preset') preset,json_extract(j.config,'$.policy.version') policy,g.opponent,json_extract(j.config,'$.nodes') nodes from jobs j join games g on j.game=g.id where g.owner=? and (j.kind='review' or j.status!='completed') order by case j.status when 'running' then 0 when 'failed' then 1 when 'partial' then 1 when 'blocked' then 1 when 'incompatible' then 1 when 'paused' then 2 when 'queued' then 3 else 5 end,j.priority desc,j.id desc limit 200 offset ?""",
            s.owner,
            max(0, min(page, 100000)) * 200,
        )
        items = training.due(c)
        state = sync.status(c, s)
        state.update(busy=scheduler.busy, error=scheduler.error or state["error"])
        return {
            "settings": s,
            "engine": worker.health,
            "queue": q,
            "counts": dict(
                c.execute(
                    "select j.status,count(*) from jobs j join games g on g.id=j.game where g.owner=? group by j.status",
                    (s.owner,),
                )
            ),
            "coverage": coverage.overview(
                c, s, worker.tables if worker.tables.get("state") == "available" else None
            ),
            "live": worker.live.copy() if worker.live.get("owner") == s.owner else None,
            "tables": worker.tables,
            "neural": worker.neural,
            "catchup": c.execute("select count(*) from catchup where owner=?", (s.owner,)).fetchone()[0],
            "sync": state,
            "storage": str(store.HOME),
            "cpu": CPU,
            "memory": MEM,
            "due": sum(p["due"] <= now() for p in items),
            "exercises": len(items),
        }


@app.post("/api/settings")
def save(s: Settings):
    with db() as c:
        old = settings(c)
    if old.engine != s.engine:
        verify(s.engine)
    with db(True) as c:
        old = settings(c)
        c.execute("update settings set value=?", (s.model_dump_json(),))
        if old.engine != s.engine:
            c.execute(
                """update enrollment set frozen=json_set(frozen,'$.engine',?),problem=null where state in ('pending','authorized') and json_extract(frozen,'$.engine')=? and game in (select id from games where owner=?)""",
                (s.engine, old.engine, s.owner),
            )
        if old.owner != s.owner:
            c.execute(
                "update jobs set status='paused',stop_reason='profile change',generation=generation+1 where status in ('queued','running','blocked') and game in (select id from games where owner=?)",
                (old.owner,),
            )
            scheduler.error = None
    if s.sync and (not old.sync or old.owner != s.owner):
        scheduler.trigger.set()
    worker.default = None
    worker.refresh.set()
    return s


@app.post("/api/probe")
def probe():
    with db() as c:
        s = settings(c)
    return worker.probe(s)


@app.post("/api/sync")
def synchronize(history: bool = False):
    if scheduler.busy:
        raise ValueError("Already syncing")
    scheduler.history = history
    scheduler.trigger.set()
    return True


class Import(Model):
    text: str = Field(min_length=1, max_length=5000000)
    finished: bool = Field(strict=True)
    study: bool = False


@app.post("/api/import")
def manual(data: Import):
    if not data.finished:
        raise ValueError("Confirm finished games only")
    if not data.text.strip():
        raise ValueError("Paste a finished game")
    records = list(ingest.split(data.text))
    if not 1 <= len(records) <= 500:
        raise ValueError("Import 1–500 games per batch")
    out = []
    with db() as c:
        s = settings(c)
    for raw in records:
        try:
            with db(True) as c:
                r = ingest.ingest(c, s.owner, raw, data.study)
            out.append(r)
        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            OverflowError,
            RecursionError,
            sqlite3.IntegrityError,
        ) as e:
            out.append({"status": "Rejected", "error": str(e)[:200]})
    return out


@app.get("/api/games")
def games(f: Annotated[reports.Filters, Depends()]):
    with db() as c:
        return reports.library(c, f)


@app.get("/api/games/{gid}")
def detail(gid: int):
    with db() as c:
        return reports.detail(c, game(c, gid))


class Notes(Model):
    notes: str = Field(max_length=30000)
    reviewed: bool


@app.post("/api/games/{gid}")
def edit(gid: int, n: Notes):
    with db(True) as c:
        game(c, gid)
        c.execute("update games set reviewed=?,notes=? where id=?", (n.reviewed, n.notes, gid))
    return True


@app.get("/api/games/{gid}/pgn")
def pgn(gid: int, annotated: bool = False):
    with db() as c:
        g = game(c, gid)
        text = reports.annotated(c, g) if annotated else g["raw"]
        return Response(
            text,
            media_type="application/x-chess-pgn",
            headers={
                "Content-Disposition": f'attachment; filename="plytrace-{gid}{"-annotated" if annotated else ""}.pgn"'
            },
        )


@app.post("/api/neural/probe")
def inspect_neural():
    worker.inspect.set()
    worker.refresh.set()
    return True


@app.get("/api/games/{gid}/progress")
def progress(gid: int):
    with db() as c:
        g = one(c, "select id,active,revision from games where id=? and owner=?", gid, settings(c).owner)
        return reports.progress(c, g)


@app.post("/api/games/{gid}/activate/{jid}")
def activate(gid: int, jid: int):
    with db(True) as c:
        jobs.activate(c, game(c, gid), jid)
    return True


@app.post("/api/games/{gid}/exclude")
def exclude(gid: int):
    with db(True) as c:
        jobs.exclude(c, game(c, gid))
    return True


class Neural(Model):
    primary: int
    anchor: int = Field(ge=0, le=1000)
    moves: list[str] = Field(default_factory=list, max_length=64)


@app.post("/api/games/{gid}/neural")
def neural(gid: int, data: Neural):
    with db() as c:
        s = settings(c)
    config = lc0.config(s, data.primary, data.moves)
    with db(True) as c:
        g = game(c, gid)
        j = one(
            c,
            "select j.config,j.kind,r.history,r.data from jobs j join results r on r.job=j.id where j.id=? and j.game=? and j.revision=? and j.kind in ('focus','review','branch') and r.ply=?",
            data.primary,
            gid,
            g["revision"],
            data.anchor,
        )
        if load(j["config"]).get("branch", []) != data.moves:
            raise ValueError("Select the matching decision")
        if data.moves:
            _, ps = study.replay(g, data.anchor, data.moves)
            p = ps[-1]
        else:
            study.anchor(g, data.anchor)
            p = load(g["plies"])[data.anchor]
        if j["history"] != p["history"] or load(j["data"])["played"]["pv"][0] != p["uci"]:
            raise ValueError("Primary decision mismatch")
        return jobs.enqueue(c, g, s, 45, data.anchor, branch=data.moves, secondary=config)


@app.get("/api/neural/{jid}")
def verification(jid: int):
    with db() as c:
        j = one(
            c,
            "select j.status,j.error,j.config,r.data from jobs j join games g on j.game=g.id left join results r on r.job=j.id where j.id=? and g.owner=? and g.revision=j.revision and j.kind='lc0'",
            jid,
            settings(c).owner,
        )
        return {**j, "data": load(j["data"]) if j["data"] else None, "config": load(j["config"])}


class Variation(Model):
    ply: int = Field(ge=0, le=1000)
    prefix: list[str] = Field(default_factory=list, max_length=64)
    moves: list[str] = Field(min_length=1, max_length=128)


@app.post("/api/games/{gid}/line")
def branch(gid: int, data: Variation):
    with db() as c:
        b, _ = study.replay(game(c, gid), data.ply, data.prefix)
    frames = study.explain(b, data.moves)
    return {"frames": frames, "fens": [p["post"] for p in frames], "san": [p["san"] for p in frames]}


class Lease(Model):
    token: str = Field(pattern=r"^[a-f0-9-]{36}$")


@app.post("/api/focus/{jid}/release")
def release(jid: int, data: Lease):
    with db(True) as c:
        jobs.release(c, jid, data.token)
    return True


class Explore(Model):
    token: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    anchor: int = Field(ge=0, le=1000)
    moves: list[str] = Field(min_length=1, max_length=64)
    deep: bool = False
    preset: Literal["Preview", "Standard", "Deep", "Quality", "Exhaustive"] | None = None


@app.post("/api/games/{gid}/explore")
def explore(gid: int, data: Explore):
    with db() as c:
        s = settings(c)
    table, sha = resources.pin(s), verify(s.engine)
    with db(True) as c:
        g = game(c, gid)
        study.replay(g, data.anchor, data.moves)
        s.preset = data.preset or ("Deep" if data.deep else s.interactive)
        jid = jobs.enqueue(
            c, g, s, 70, data.anchor, branch=data.moves, table=table, sha=sha, token=data.token
        )
        j = one(c, "select status from jobs where id=?", jid)
        return {"id": jid, "cached": j["status"] == "completed"}


class Queue(Model):
    token: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    ids: list[int] = Field(default_factory=list, max_length=500)
    backlog: bool = False
    preset: store.Preset | None = None
    ply: int | None = None


@app.post("/api/queue")
def queue(data: Queue):
    with db() as c:
        s = settings(c)
    if data.preset:
        s.preset = data.preset
    if data.backlog:
        if data.ply is not None or data.ids:
            raise ValueError("Choose backlog or individual games")
        with db(True) as c:
            if s.owner != settings(c).owner:
                raise ValueError("Profile changed")
            ids = coverage.authorize(c, s)
        worker.refresh.set()
        return ids
    ids = data.ids
    if data.ply is not None and len(ids) != 1:
        raise ValueError("Choose one decision")
    table, sha = resources.pin(s), verify(s.engine)
    with db(True) as c:
        return [
            jobs.enqueue(
                c,
                game(c, i),
                s,
                65 if data.ply is not None else 10,
                data.ply,
                sha=sha,
                table=table,
                token=data.token,
            )
            for i in ids
        ]


@app.post("/api/jobs/{jid}/{action}")
def control(jid: int, action: str):
    with db(True) as c:
        jobs.control(c, jid, action)
    return True


@app.get("/api/focus/{jid}")
def focus(jid: int):
    with db() as c:
        j = one(
            c,
            "select j.* from jobs j join games g on g.id=j.game where j.id=? and g.owner=? and j.kind in ('focus','branch') and j.revision=g.revision",
            jid,
            settings(c).owner,
        )
        cfg = load(j["config"])
        score = None
        if j["status"] == "completed":
            g = game(c, j["game"])
            ps = load(g["plies"])
            i = j["target"]
            if j["kind"] == "branch":
                _, ps = study.replay(g, i, cfg["branch"])
                i = len(ps) - 1
            row = one(c, "select history,data from results where job=?", jid)
            if row["history"] != ps[i]["history"]:
                raise ValueError("Analysis history mismatch")
            previous = None
            if i:
                # Require compatible engine settings and the exact preceding decision history.
                prev = c.execute(
                    """select r.data from results r join jobs j on r.job=j.id
                where j.game=? and j.revision=? and r.history=? and j.kind in ('branch','focus','review')
                and json_extract(r.data,'$.played.pv[0]')=?
                and json_extract(j.config,'$.sha')=? and json_extract(j.config,'$.nodes')=?
                and json_extract(j.config,'$.settings.threads')=? and json_extract(j.config,'$.settings.hash')=? and json_extract(j.config,'$.policy') is ? and json_extract(j.config,'$.tables') is ?
                order by j.id desc limit 1""",
                    (
                        g["id"],
                        g["revision"],
                        ps[i - 1]["history"],
                        ps[i - 1]["uci"],
                        cfg["sha"],
                        cfg["nodes"],
                        cfg["settings"]["threads"],
                        cfg["settings"]["hash"],
                        dump(cfg["policy"]) if cfg.get("policy") else None,
                        dump(cfg["tables"]) if cfg.get("tables") else None,
                    ),
                ).fetchone()
                if prev:
                    previous = classify(ps, i - 1, load(prev[0]))
            score = classify(ps, i, load(row["data"]), previous)
        return {
            "score": score,
            "status": j["status"],
            "error": j["error"],
            "nodes": cfg["nodes"],
            "engine": cfg.get("engine"),
        }


@app.get("/api/analytics")
def analytics(f: Annotated[reports.Filters, Depends()]):
    with db() as c:
        return reports.analytics(c, f)


@app.get("/api/practice")
def practice():
    with db() as c:
        return training.due(c)


@app.get("/api/practice/{pid}")
def exercise(pid: int):
    with db() as c:
        d, b = training.puzzle(c, pid)
        return {
            "fen": b.fen(),
            "goal": d["goal"],
            "side": "white" if b.turn else "black",
            "legal": [m.uci() for m in b.legal_moves],
        }


class Attempt(Model):
    move: str = Field(default="", max_length=5)
    reveal: bool = False


@app.post("/api/practice/{pid}")
def attempt(pid: int, a: Attempt):
    with db(True) as c:
        d, b = training.puzzle(c, pid)
        if a.reveal:
            return training.record(c, d, None, True)
        if not b.parse_uci(a.move):
            raise ValueError("Choose a legal move")
        r = load(d["data"])
        if a.move == r["best"]["pv"][0]:
            r = dict(r, played=r["best"], loss=0)
        elif a.move != r["played"]["pv"][0]:
            cfg = load(d["config"])
            cached = c.execute(
                """select r.data from results r join jobs j on j.id=r.job
                where j.game=? and j.revision=(select revision from games where id=j.game) and j.kind='verify'
                and j.status='completed' and j.target=? and j.answer=? and r.history=?
                and json_extract(j.config,'$.sha')=? and json_extract(j.config,'$.nodes')=?
                and json_extract(j.config,'$.version')=? and json_extract(j.config,'$.settings.threads')=?
                and json_extract(j.config,'$.settings.hash')=? and json_extract(j.config,'$.policy') is ? and json_extract(j.config,'$.tables') is ? limit 1""",
                (
                    d["game"],
                    d["ply"],
                    a.move,
                    d["history"],
                    cfg["sha"],
                    cfg["nodes"],
                    cfg["version"],
                    cfg["settings"]["threads"],
                    cfg["settings"]["hash"],
                    dump(cfg["policy"]) if cfg.get("policy") else None,
                    dump(cfg["tables"]) if cfg.get("tables") else None,
                ),
            ).fetchone()
            if cached:
                return training.record(c, d, a.move, False, load(cached[0]))
            s = Settings(**cfg["settings"])
            try:
                if (
                    verify(s.engine) != cfg["sha"]
                    or (cfg.get("policy") and cfg["policy"] != policy.policy(s))
                    or cfg["version"] != store.VERSION
                ):
                    raise ValueError("Different engine")
                jid = jobs.enqueue(
                    c, game(c, d["game"]), s, 60, d["ply"], a.move, table=cfg.get("tables"), original=cfg
                )
            except (ValueError, OSError):
                return {"unavailable": "The original engine is unavailable. Your answer is ungraded."}
            j = one(c, "select status from jobs where id=?", jid)
            if j["status"] != "completed":
                return {"checking": jid}
            r = load(one(c, "select data from results where job=?", jid)["data"])
        return training.record(c, d, a.move, False, r)


@app.get("/api/check/{jid}")
def check(jid: int):
    with db() as c:
        return one(
            c,
            "select j.status from jobs j join games g on j.game=g.id where g.owner=? and j.id=? and j.kind='verify'",
            settings(c).owner,
            jid,
        )


@app.get("/api/export/{kind}")
def export(kind: Literal["backup", "personal"]):
    suffix = ".sqlite" if kind == "backup" else ".zip"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with db() as c:
            if kind == "backup":
                dest = sqlite3.connect(path)
                try:
                    c.backup(dest)
                finally:
                    dest.close()
            else:
                c.execute("begin")
                owner = settings(c).owner
                with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                    for r in c.execute("select * from games where owner=?", (owner,)):
                        z.writestr(f"{r['id']}.pgn", r["raw"])
                        z.writestr(f"{r['id']}.json", dump(reports.detail(c, dict(r))))
                    for row in c.execute(
                        "select j.id,j.config,r.data from jobs j join games g on g.id=j.game join results r on r.job=j.id where j.kind='lc0' and g.owner=?",
                        (owner,),
                    ):
                        z.writestr(
                            f"verification/{row[0]}.json",
                            dump({"config": load(row[1]), "result": load(row[2])}),
                        )
                    z.writestr(
                        "attempts.json",
                        dump(
                            rows(
                                c,
                                "select a.* from attempts a join puzzles p on p.id=a.puzzle where p.owner=?",
                                owner,
                            )
                        ),
                    )
        return FileResponse(
            path, filename="plytrace-" + kind + suffix, background=BackgroundTask(path.unlink)
        )
    except BaseException:
        path.unlink(missing_ok=True)
        raise


app.mount("/", StaticFiles(directory=ROOT / "frontend/dist/studio", html=True, check_dir=False))
