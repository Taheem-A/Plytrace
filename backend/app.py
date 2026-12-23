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

from . import db as store
from . import ingest, jobs, reports, study, sync, training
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
def status():
    with db() as c:
        s = settings(c)
        q = rows(
            c,
            """select j.id,j.kind,j.game,j.status,j.done,j.total,j.elapsed,j.error,j.priority,g.opponent,json_extract(j.config,'$.nodes') nodes from jobs j join games g on j.game=g.id where g.owner=? and j.kind not in ('verify','branch') order by case j.status when 'running' then 0 when 'queued' then 1 when 'paused' then 2 when 'partial' then 3 when 'failed' then 4 else 5 end,j.priority desc,j.id desc limit 200""",
            s.owner,
        )
        items = training.due(c)
        state = sync.status(c, s)
        state.update(busy=scheduler.busy, error=scheduler.error or state["error"])
        return {
            "settings": s,
            "engine": worker.health,
            "queue": q,
            "sync": state,
            "storage": str(store.HOME),
            "cpu": CPU,
            "memory": MEM,
            "due": sum(p["due"] <= now() for p in items),
            "exercises": len(items),
        }


@app.post("/api/settings")
def save(s: Settings):
    with db(True) as c:
        old = settings(c)
        if old.engine != s.engine:
            verify(s.engine)
        c.execute("update settings set value=?", (s.model_dump_json(),))
        if old.owner != s.owner:
            c.execute(
                "update jobs set status='paused' where status in ('queued','running') and game in (select id from games where owner=?)",
                (old.owner,),
            )
            scheduler.error = None
    if s.sync and (not old.sync or old.owner != s.owner):
        scheduler.trigger.set()
    if (s.engine, s.threads, s.hash) != (old.engine, old.threads, old.hash):
        worker.probe(s)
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


class Explore(Model):
    anchor: int = Field(ge=0, le=1000)
    moves: list[str] = Field(min_length=1, max_length=64)
    deep: bool = False


@app.post("/api/games/{gid}/explore")
def explore(gid: int, data: Explore):
    with db(True) as c:
        g = game(c, gid)
        study.replay(g, data.anchor, data.moves)
        s = settings(c)
        s.preset = "Deep" if data.deep else "Preview"
        jid = jobs.enqueue(c, g, s, 70, data.anchor, branch=data.moves)
        j = one(c, "select status from jobs where id=?", jid)
        return {"id": jid, "cached": j["status"] == "completed"}


class Queue(Model):
    ids: list[int] = Field(default_factory=list, max_length=500)
    backlog: bool = False
    preset: Literal["Standard", "Preview", "Deep", "Custom"] | None = None
    ply: int | None = None


@app.post("/api/queue")
def queue(data: Queue):
    with db(True) as c:
        s = settings(c)
        if data.preset:
            s.preset = data.preset
        ids = data.ids
        if data.backlog:
            ids = [
                r[0]
                for r in c.execute(
                    "select id from games where owner=? and active is null and side is not null order by date desc,ended desc",
                    (s.owner,),
                )
            ]
        if data.ply is not None and len(ids) != 1:
            raise ValueError("Choose one decision")
        sha = verify(s.engine)
        return [
            jobs.enqueue(
                c,
                game(c, i),
                s,
                40 if data.ply is not None else 2 if data.backlog else 10,
                data.ply,
                sha=sha,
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
                and json_extract(j.config,'$.settings.threads')=? and json_extract(j.config,'$.settings.hash')=?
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
                and json_extract(j.config,'$.settings.hash')=? limit 1""",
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
                ),
            ).fetchone()
            if cached:
                return training.record(c, d, a.move, False, load(cached[0]))
            s = Settings(**cfg["settings"])
            try:
                if verify(s.engine) != cfg["sha"]:
                    raise ValueError("Different engine")
                jid = jobs.enqueue(c, game(c, d["game"]), s, 60, d["ply"], a.move)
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
