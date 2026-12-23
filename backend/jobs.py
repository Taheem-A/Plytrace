import logging
import threading
import time

from . import study, training
from .classify import CLASSIFIER
from .db import VERSION, Settings, db, digest, dump, insert, load, now, one, settings
from .engine import Engine, compare, root, verify


def enqueue(c, g, s, priority=10, target=None, answer=None, sha=None, branch=None):
    if target is not None and not 0 <= target < g["total"] + int(bool(branch)):
        raise ValueError("Decision outside game")
    kind = "verify" if answer else "focus" if target is not None else "review"
    config = {
        "settings": s.model_dump(include={"threads", "hash", "engine", "preset", "custom"}),
        "sha": sha or verify(s.engine),
        "nodes": s.nodes,
        "version": VERSION,
    }
    if branch:
        kind = "branch"
        config["branch"] = branch
    if kind in ("branch", "focus"):
        config["classifier"] = CLASSIFIER
    key = digest([g["id"], g["revision"], config, target, answer])
    previous = c.execute("select * from jobs where key=?", (key,)).fetchone()
    if (
        branch
        and (not previous or previous["status"] not in ("queued", "running", "completed"))
        and c.execute(
            "select count(*) from jobs where kind='branch' and status in ('queued','running')"
        ).fetchone()[0]
        >= 6
    ):
        raise ValueError("Preview queue is full. Retry shortly.")
    if previous:
        jid = previous["id"]
        if priority >= 10:
            c.execute(
                "update jobs set priority=?, status=case when status in ('failed','partial','canceled','paused','stale') then 'queued' else status end,error=null,failures=0 where id=?",
                (priority, jid),
            )
    else:
        jid = insert(
            c,
            "jobs",
            game=g["id"],
            revision=g["revision"],
            key=key,
            config=dump(config),
            kind=kind,
            target=target,
            answer=answer,
            priority=priority,
            status="queued",
            total=1 if target is not None else g["total"],
            created=now(),
        )
    if kind == "review" and (not g["active"] or priority >= 10):
        c.execute(
            "update jobs set status='paused' where game=? and kind='review' and id!=? and status in ('queued','running')",
            (g["id"], jid),
        )
        c.execute("update games set active=? where id=?", (jid, g["id"]))
        if previous and g["active"] != jid:
            for i, data in c.execute("select ply,data from results where job=?", (jid,)):
                training.create(c, g, jid, i, load(data))
        c.execute(
            "update enrollment set state='scheduled',requested=?,problem=null,frozen=null,changed=? where game=?",
            (jid, now(), g["id"]),
        )
    return jid


def control(c, jid, action):
    j = one(
        c,
        "select j.*,g.active from jobs j join games g on g.id=j.game where j.id=? and g.owner=?",
        jid,
        settings(c).owner,
    )
    allowed = {
        "pause": ("running", "queued"),
        "cancel": ("paused", "queued", "running", "failed", "partial"),
        "resume": ("paused",),
        "retry": ("failed", "partial", "canceled"),
        "first": ("queued", "running"),
    }
    if j["status"] not in allowed.get(action, ()):
        raise ValueError("Job state has changed. Refresh the queue.")
    status = {"pause": "paused", "cancel": "canceled", "first": j["status"]}.get(action, "queued")
    if status == "queued" and j["kind"] == "review" and j["active"] != jid:
        raise ValueError("Select this preset again in the library.")
    c.execute("update jobs set status=?,priority=50,error=null,failures=0 where id=?", (status, jid))


def recover(c):
    c.execute("update jobs set status='queued' where status='running'")
    c.execute("update jobs set status='stale' where json_extract(config,'$.version')!=?", (VERSION,))


def claim(c):
    r = c.execute(
        "select * from jobs where status='queued' order by priority desc,id limit 1"
    ).fetchone()
    if r:
        c.execute("update jobs set status='running' where id=?", (r["id"],))
        return dict(r)


class Worker:
    def __init__(self):
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, name="analysis", daemon=True)
        self.engine = None
        self.identity = None
        self.lock = threading.Lock()
        self.health = {"error": "Checking Stockfish…"}

    def close(self):
        if self.engine:
            self.engine.close()
        self.engine = None

    def ensure(self, s):
        identity = (s.engine, s.threads, s.hash)
        if not self.engine or self.identity != identity:
            self.close()
            self.engine = Engine(s)
            self.identity = identity
        self.health = self.engine.meta
        return self.engine

    def probe(self, s):
        with self.lock:
            self.close()
            try:
                self.ensure(s)
            except Exception as e:  # noqa: BLE001 - isolate optional engine from web service
                self.health = {"error": str(e)[:240]}
            return self.health

    def step(self, j):
        t = time.monotonic()
        with db() as c:
            g = one(c, "select * from games where id=?", j["game"])
        cfg = load(j["config"])
        s = Settings(**cfg["settings"])
        i = j["target"] if j["target"] is not None else j["done"]
        if cfg["version"] != VERSION or g["revision"] != j["revision"]:
            with db(True) as c:
                c.execute("update jobs set status='stale' where id=?", (j["id"],))
            return
        if j["kind"] == "branch":
            b, _ = study.replay(g, i, cfg["branch"][:-1])
            p = study.decision(b, cfg["branch"][-1])
        else:
            b = root(g, i)
            p = load(g["plies"])[i]
        with self.lock:
            e = self.ensure(s)
            if e.meta["sha"] != cfg["sha"]:
                raise ValueError("Engine changed. Queue a new analysis.")
            cfg["engine"] = e.meta
            result = compare(e, b, j["answer"] or p["uci"], cfg["nodes"])
        with db(True) as c:
            status = one(c, "select status from jobs where id=?", j["id"])["status"]
            if status in ("canceled", "stale"):
                return
            insert(c, "results", job=j["id"], ply=i, history=p["history"], data=dump(result))
            done = j["done"] + 1
            state = "completed" if done == j["total"] else "queued" if status == "running" else status
            c.execute(
                "update jobs set done=?,elapsed=elapsed+?,config=?,failures=0,status=?,error=null where id=?",
                (done, time.monotonic() - t, dump(cfg), state, j["id"]),
            )
            if j["kind"] == "review":
                training.create(c, g, j["id"], i, result)

    def loop(self):
        with db(True) as c:
            recover(c)
            s = settings(c)
        self.probe(s)
        while not self.stop.is_set():
            with db(True) as c:
                j = claim(c)
            if not j:
                self.stop.wait(0.35)
                continue
            try:
                self.step(j)
            except Exception as exc:  # noqa: BLE001 - durable retry boundary
                logging.getLogger(__name__).warning("Analysis job %s: %s", j["id"], exc)
                with self.lock:
                    self.close()
                    self.health = {"error": str(exc)[:200] or "Engine timed out"}
                with db(True) as c:
                    state = "queued" if j["failures"] < 1 else "partial" if j["done"] else "failed"
                    c.execute(
                        "update jobs set status=?,failures=failures+1,error=? where id=? and status='running'",
                        (state, self.health["error"], j["id"]),
                    )
                self.stop.wait(0.5)
        self.close()

    def shutdown(self):
        self.stop.set()
        self.thread.join(3)
        if self.thread.is_alive() and self.engine:
            self.engine.proc.close()
            self.thread.join(4)
