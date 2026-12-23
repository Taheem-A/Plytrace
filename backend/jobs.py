import logging
import threading
import time

from . import lc0, policy, resources, study, training, uci
from .classify import CLASSIFIER
from .db import VERSION, Settings, db, digest, dump, insert, load, now, one, settings
from .engine import Engine, compare, root, verify


def activate(c, g, jid):
    one(
        c,
        "select id from jobs where game=? and revision=? and id=? and kind='review' and status='completed' and done=total",
        g["id"],
        g["revision"],
        jid,
    )
    c.execute("update games set active=? where id=?", (jid, g["id"]))
    if g["active"] != jid:
        for i, data in c.execute("select ply,data from results where job=?", (jid,)):
            training.create(c, g, jid, i, load(data))


def primary(s, sha, table):
    keys = {"threads", "hash", "engine", "preset", "timeCap"}
    if table:
        keys.add("syzygy")
    if s.preset == "Custom":
        keys.update({"custom", "customCap"})
    return {
        "settings": s.model_dump(include=keys),
        "sha": sha,
        "nodes": s.nodes,
        "version": VERSION,
        "schema": policy.SCHEMA,
        "policy": policy.policy(s),
        "classifier": CLASSIFIER,
        "tables": table,
    }


def enqueue(
    c,
    g,
    s,
    priority=10,
    target=None,
    answer=None,
    sha=None,
    branch=None,
    table=None,
    secondary=None,
    original=None,
    token=None,
):
    if target is not None and not 0 <= target < g["total"] + int(bool(branch)):
        raise ValueError("Decision outside game")
    kind = "verify" if answer else "branch" if branch else "focus" if target is not None else "review"
    if secondary:
        kind = "lc0"
        config = secondary
    else:
        config = primary(s, sha or verify(s.engine), table)
        if original and not original.get("policy"):
            config = {k: original[k] for k in ("settings", "sha", "nodes", "version")}
        if branch:
            config["branch"] = branch
    key = digest([g["owner"], g["id"], g["revision"], kind, config, target, answer])
    previous = c.execute("select * from jobs where key=?", (key,)).fetchone()
    if (
        kind in ("branch", "focus", "lc0", "verify")
        and (not previous or previous["status"] not in ("queued", "running", "completed"))
        and c.execute(
            "select count(*) from jobs where kind!='review' and status in ('queued','running')"
        ).fetchone()[0]
        >= 6
    ):
        raise ValueError("Preview queue is full. Retry shortly.")
    if previous:
        jid = previous["id"]
        if priority >= 10:
            c.execute(
                "update jobs set priority=?, status=case when status in ('failed','partial','canceled','paused','stale','incompatible','blocked') then 'queued' else status end,error=null,failures=0 where id=?",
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
    if kind in ("branch", "focus") and (not previous or previous["status"] != "completed"):
        c.execute("insert or ignore into subscribers values(?,?)", (jid, token or "durable"))
    if kind == "review" and (not g["active"] or priority >= 10):
        c.execute(
            "update jobs set status='paused',generation=generation+1,stop_reason='superseded' where game=? and kind='review' and id!=? and status in ('queued','running','blocked')",
            (g["id"], jid),
        )
        if previous and previous["status"] == "completed":
            activate(c, g, jid)
        elif not c.execute(
            "select 1 from jobs where id=? and status='completed' and revision=?",
            (g["active"], g["revision"]),
        ).fetchone():
            c.execute("update games set active=? where id=?", (jid, g["id"]))
        c.execute(
            "update enrollment set state='scheduled',requested=?,problem=null,frozen=null,changed=? where game=?",
            (jid, now(), g["id"]),
        )
    return jid


def release(c, jid, token):
    removed = c.execute(
        "delete from subscribers where job=? and token=? and job in (select j.id from jobs j join games g on g.id=j.game where g.owner=? and j.id=?)",
        (jid, token, settings(c).owner, jid),
    ).rowcount
    if removed and not c.execute("select 1 from subscribers where job=?", (jid,)).fetchone():
        c.execute(
            "update jobs set status='canceled',generation=generation+1,stop_reason='left preview' where id=? and kind in ('branch','focus') and status in ('queued','running')",
            (jid,),
        )


def exclude(c, g):
    c.execute(
        "update jobs set status='paused',stop_reason='excluded',generation=generation+1 where game=? and kind='review' and status in ('queued','running','blocked')",
        (g["id"],),
    )
    c.execute("update enrollment set state='excluded',changed=? where game=?", (now(), g["id"]))


def control(c, jid, action):
    j = one(
        c,
        "select j.*,g.active,e.requested from jobs j join games g on g.id=j.game left join enrollment e on e.game=g.id where j.id=? and g.owner=?",
        jid,
        settings(c).owner,
    )
    allowed = {
        "pause": ("running", "queued", "blocked"),
        "cancel": ("paused", "queued", "running", "failed", "partial", "blocked", "incompatible"),
        "resume": ("paused",),
        "retry": ("failed", "partial", "canceled"),
        "first": ("queued", "running"),
    }
    if j["status"] not in allowed.get(action, ()):
        raise ValueError("Job state has changed. Refresh the queue.")
    status = {"pause": "paused", "cancel": "canceled", "first": j["status"]}.get(action, "queued")
    if status == "queued" and j["kind"] == "review" and (j["requested"] or j["active"]) != jid:
        raise ValueError("Select this preset again in the library.")
    c.execute(
        "update jobs set status=?,priority=50,error=null,failures=0,generation=generation+?,stop_reason=? where id=?",
        (status, int(action != "first"), status if status in ("paused", "canceled") else None, jid),
    )


def recover(c):
    c.execute(
        "update jobs set status='canceled',stop_reason='left preview' where status in ('queued','running') and id in (select job from subscribers group by job having max(token='durable')=0)"
    )
    c.execute("delete from subscribers where token!='durable'")
    c.execute("update jobs set status='queued' where status='running'")
    c.execute("update jobs set status='stale' where json_extract(config,'$.version')!=?", (VERSION,))


def claim(c):
    owner = settings(c).owner
    c.execute("insert or ignore into dispatch(owner) values(?)", (owner,))
    turns = one(c, "select turns from dispatch where owner=?", owner)["turns"]
    base = "select j.* from jobs j join games g on g.id=j.game where g.owner=? and j.status='queued' "
    oldest = turns % 8 == 7
    r = (
        c.execute(base + "and j.kind='review' order by j.id limit 1", (owner,)).fetchone()
        if oldest
        else None
    )
    fair = r is not None
    if not r:
        r = c.execute(base + "order by j.priority desc,g.ended desc,j.id limit 1", (owner,)).fetchone()
    if r:
        c.execute("update dispatch set turns=turns+1 where owner=?", (owner,))
        c.execute("update jobs set status='running' where id=?", (r["id"],))
        return dict(r, fair=fair)


def valid(c, j):
    return c.execute(
        "select 1 from jobs j join games g on g.id=j.game where j.id=? and j.generation=? and j.status='running' and j.done=? and j.revision=g.revision",
        (j["id"], j["generation"], j["done"]),
    ).fetchone()


class Phases:
    def __init__(self, w, e, j, g, i):
        self.worker, self.engine, self.job, self.game, self.ply = w, e, j, g, i
        self.seq = 0
        self.protected = j.get("fair", False)

    def interrupt(self):
        if self.worker.stop.is_set():
            return "shutdown"
        j = self.job
        with db() as c:
            if not valid(c, j):
                return "superseded"
            if (
                not self.protected
                and c.execute(
                    "select 1 from jobs j join games g on g.id=j.game where g.owner=? and j.status='queued' and j.priority>? limit 1",
                    (self.game["owner"], j["priority"]),
                ).fetchone()
            ):
                return "priority preemption"
        return None

    def search(self, b, nodes, move=None, count=1):
        j = self.job
        self.seq += 1
        key = (j["id"], self.ply, digest([self.seq, nodes, str(move), count]))
        history = study.history(b)
        with db() as c:
            row = c.execute(
                "select data,history from phases where job=? and ply=? and name=?", key
            ).fetchone()
            if row:
                if history != row["history"]:
                    raise ValueError("Phase history changed")
                return load(row["data"])
        if reason := self.interrupt():
            raise uci.Interrupted(reason)
        phase = "candidates" if count > 1 else "restricted" if move else "preferred"
        w = self.worker
        w.live = {
            "owner": self.game["owner"],
            "id": j["id"],
            "game": j["game"],
            "ply": self.ply,
            "phase": phase,
            "pass": self.seq,
            "target": nodes,
            "kind": j["kind"],
        }
        self.engine.interrupt = self.interrupt
        self.engine.progress = lambda info: w.live.update(info)
        if j["kind"] != "lc0":
            cfg = load(j["config"])
            if cfg.get("tables") and resources.pin(Settings(**cfg["settings"])) != cfg["tables"]:
                raise Incompatible("Table manifest changed during analysis")
        data = self.engine.search(b, nodes, move, count)
        self.protected = False
        with db(True) as c:
            if not valid(c, j):
                raise uci.Interrupted("superseded")
            c.execute("insert into phases values(?,?,?,?,?)", (*key, history, dump(data)))
            c.execute(
                "update jobs set delivered=delivered+?,elapsed=elapsed+? where id=?",
                (data[0].get("actualNodes", 0), data[0].get("elapsed", 0), j["id"]),
            )
        return data


class Incompatible(ValueError):
    pass


class Blocked(ValueError):
    pass


class Worker:
    def __init__(self):
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, name="analysis", daemon=True)
        self.engine = None
        self.identity = None
        self.live = {}
        self.neural = {}
        self.tables = {}
        self.inspect = threading.Event()
        self.secondary = None
        self.default = None
        self.refresh = threading.Event()
        self.lock = threading.Lock()
        self.health = {"error": "Checking Stockfish…"}

    def close(self):
        if self.engine:
            self.engine.close()
        self.engine = None

    def ensure(self, s, table=None, sha=None):
        identity = (s.engine, s.threads, s.hash, s.timeCap, table, sha or verify(s.engine))
        if not self.engine or self.identity != identity:
            self.close()
            self.engine = Engine(s, table)
            self.identity = identity
        self.health = self.engine.meta
        return self.engine

    def probe(self, s):
        if not self.lock.acquire(blocking=False):
            return {**self.health, "busy": True}
        try:
            self.default = s.engine
            self.close()
            try:
                self.ensure(s, resources.pin(s))
            except Exception as e:  # noqa: BLE001 - isolate optional engine from web service
                self.health = {"error": str(e)[:240]}
            return self.health

        finally:
            self.lock.release()

    def step(self, j):
        cfg = load(j["config"])
        s = Settings(**cfg["settings"])
        i = j["target"] if j["target"] is not None else j["done"]
        with db() as c:
            g = one(c, "select * from games where id=?", j["game"])
            if not valid(c, j):
                return
            if j["kind"] == "lc0":
                primary_row = one(
                    c,
                    "select r.* from results r join jobs q on q.id=r.job where q.game=? and q.revision=? and r.job=? and r.ply=?",
                    j["game"],
                    j["revision"],
                    cfg["primary"],
                    i,
                )
        if cfg.get("branch"):
            b, _ = study.replay(g, i, cfg["branch"][:-1])
            p = study.decision(b, cfg["branch"][-1])
        else:
            b = root(g, i)
            p = load(g["plies"])[i]
        if p["history"] != study.history(b):
            raise Incompatible("History changed")
        if cfg["version"] != VERSION or (
            cfg.get("policy") and (cfg["policy"] != policy.policy(s) or cfg["schema"] != policy.SCHEMA)
        ):
            raise Incompatible("Search policy changed")
        with self.lock:
            if j["kind"] == "lc0":
                if (
                    cfg["adapter"] != lc0.VERSION
                    or resources.neural(s) != cfg["pin"]
                    or primary_row["history"] != p["history"]
                ):
                    raise Incompatible("Secondary resources or history changed")
                self.secondary = lc0.Adapter(s, cfg["pin"])
                try:
                    cfg["engine"] = self.secondary.meta
                    result = lc0.compare(
                        Phases(self, self.secondary, j, g, i),
                        b,
                        p["uci"],
                        s.visits,
                        load(primary_row["data"]),
                    )
                    self.neural = cfg["engine"]
                finally:
                    self.secondary.close()
                    self.secondary = None
            else:
                table = cfg.get("tables")
                try:
                    sha = verify(s.engine)
                except (ValueError, OSError) as err:
                    raise Blocked(str(err)) from err
                if sha != cfg["sha"] or table != resources.pin(s):
                    raise Incompatible("Engine or table manifest changed. Queue a new review.")
                e = self.ensure(s, table, sha)
                if (
                    e.meta["sha"] != sha
                    or cfg.get("engine", {}).get("networks", e.meta["networks"]) != e.meta["networks"]
                ):
                    raise Incompatible("Engine identity changed")
                cfg["engine"] = e.meta
                result = compare(
                    Phases(self, e, j, g, i),
                    b,
                    j["answer"] or p["uci"],
                    cfg["nodes"],
                    cfg.get("policy"),
                    j["kind"] in ("branch", "focus"),
                )
                result["tablebase"] = resources.supplement(s.syzygy, table, b, result)
        with db(True) as c:
            if not valid(c, j):
                return
            insert(c, "results", job=j["id"], ply=i, history=p["history"], data=dump(result))
            c.execute("delete from phases where job=? and ply=?", (j["id"], i))
            c.execute("delete from subscribers where job=?", (j["id"],))
            done = j["done"] + 1
            state = "completed" if done == j["total"] else "queued"
            c.execute(
                "update jobs set done=?,config=?,failures=0,status=?,error=null,stop_reason=? where id=?",
                (done, dump(cfg), state, ", ".join(result.get("unresolved", [])) or None, j["id"]),
            )
            if j["kind"] == "review":
                current = one(c, "select * from games where id=?", g["id"])
                if current["active"] == j["id"]:
                    training.create(c, current, j["id"], i, result)
                elif state == "completed":
                    activate(c, current, j["id"])

    def maintain(self):
        from . import coverage

        self.refresh.clear()
        with db() as c:
            s = settings(c)
            blocked = c.execute(
                "select distinct json_extract(config,'$.settings.engine'),json_extract(config,'$.sha') from jobs where status='blocked'"
            ).fetchall()
        for path, sha in blocked:
            try:
                if verify(path) != sha:
                    continue
            except (ValueError, OSError):
                continue
            with db(True) as c:
                c.execute(
                    "update jobs set status='queued',error=null where status='blocked' and json_extract(config,'$.settings.engine')=? and json_extract(config,'$.sha')=?",
                    (path, sha),
                )
        self.tables = resources.tables(s.syzygy)
        pin = resources.neural(s)
        if self.inspect.is_set() and pin["state"] in ("configured", "select backend"):
            self.inspect.clear()
            try:
                with self.lock:
                    adapter = lc0.Adapter(s, pin, True)
                    self.neural = adapter.meta
                    adapter.close()
            except Exception as exc:  # noqa: BLE001
                self.neural = {"state": "failed", "pin": pin, "error": str(exc)[:180]}
        elif self.neural.get("pin") != pin:
            self.neural = pin
        if self.health.get("error") or self.default != s.engine:
            self.probe(s)
        coverage.reconcile(2)

    def fail(self, j, exc):
        error = str(exc)[:200] or "Engine timed out"
        state = "queued"
        interrupted = isinstance(exc, uci.Interrupted)
        if not interrupted:
            logging.getLogger(__name__).warning("Analysis job %s: %s", j["id"], error)
            if j["kind"] != "lc0":
                self.close()
                if not isinstance(exc, Incompatible):
                    self.health = {"error": error}
            else:
                self.neural = {"state": "failed", "pin": load(j["config"])["pin"], "error": error}
            if isinstance(exc, Blocked):
                state = "blocked"
            elif isinstance(exc, Incompatible):
                state = "incompatible"
            elif j["failures"] >= 1:
                state = "partial" if j["done"] else "failed"
        with db(True) as c:
            if not valid(c, j):
                return
            c.execute(
                "update jobs set status=?,failures=failures+?,error=?,stop_reason=? where id=?",
                (state, int(not interrupted), None if interrupted else error, error, j["id"]),
            )
            if state == "blocked":
                c.execute(
                    "update jobs set status='blocked',error=? where status='queued' and json_extract(config,'$.settings.engine')=?",
                    (error, load(j["config"])["settings"]["engine"]),
                )
        if not interrupted:
            self.stop.wait(0.5)

    def loop(self):
        with db(True) as c:
            recover(c)
        due = 0.0
        while not self.stop.is_set():
            try:
                if time.monotonic() >= due or self.refresh.is_set():
                    due = time.monotonic() + 15
                    self.maintain()
                with db(True) as c:
                    j = claim(c)
                if not j:
                    self.stop.wait(0.35)
                    continue
                try:
                    self.step(j)
                except Exception as exc:  # noqa: BLE001
                    self.fail(j, exc)
                finally:
                    self.live = {}
            except Exception:  # durable maintenance boundary
                logging.getLogger(__name__).exception("Worker maintenance")
                self.stop.wait(2)
        self.close()

    def shutdown(self):
        self.stop.set()
        self.thread.join(3)
        if self.thread.is_alive():
            for e in (self.engine, self.secondary):
                if e:
                    e.proc.close()
            self.thread.join(4)
