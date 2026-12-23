"""Enrollment is atomic with import. Dispatch is bounded and independent of sync."""

from collections import Counter

from . import jobs, policy, resources
from .db import Settings, db, load, now, rows, settings
from .engine import verify


def register(c, gid, rev, owner, archive, changed):
    row = c.execute("select * from enrollment where game=?", (gid,)).fetchone()
    if row and row["revision"] == rev and (row["state"] != "manual" or not archive):
        return
    state = "waiting" if archive else "manual"
    if row and changed:
        prior = c.execute("select stop_reason from jobs where id=?", (row["requested"],)).fetchone()
        if (
            row["state"] in ("excluded", "historical")
            or prior
            and prior["stop_reason"] in ("paused", "canceled")
        ):
            state = "excluded" if row["state"] != "historical" else "historical"
    s = settings(c)
    if state == "waiting" and s.owner == owner and s.auto:
        state = "pending"
    c.execute(
        "insert or replace into enrollment(game,revision,state,frozen,changed) values(?,?,?,?,?)",
        (gid, rev, state, s.model_dump_json() if state == "pending" else None, now()),
    )


def authorize(c, s):
    ids = [
        r[0]
        for r in c.execute(
            """select game from enrollment e join games g on g.id=e.game where g.owner=? and e.state in ('historical','waiting','manual') and g.active is null""",
            (s.owner,),
        )
    ]
    c.execute(
        """update enrollment set state='authorized',frozen=?,problem=null,changed=? where state in ('historical','waiting','manual') and game in (select id from games where owner=? and active is null)""",
        (s.model_dump_json(), now(), s.owner),
    )
    return ids


def reconcile(batches=1):
    for _ in range(batches):
        with db() as c:
            s = settings(c)
            batch = rows(
                c,
                """select e.*,g.owner,g.id,g.active,g.total,g.start from enrollment e join games g on g.id=e.game and g.revision=e.revision
              where g.owner=? and (e.state='authorized' or (? and e.state in ('waiting','pending')))
              order by e.problem is not null,e.changed,g.ended desc limit 128""",
                s.owner,
                s.auto,
            )
        if not batch:
            return
        prepared: dict = {}
        for g in batch:
            key = g["frozen"]
            if key in prepared:
                continue
            frozen = Settings.model_validate_json(key) if key else s
            try:
                prepared[key] = (frozen, verify(frozen.engine), None, resources.pin(frozen))
            except (ValueError, OSError) as err:
                prepared[key] = (frozen, None, str(err)[:200], None)
        with db(True) as c:
            current = settings(c)
            if current.owner != s.owner:
                return
            for g in batch:
                row = c.execute(
                    "select state,revision,frozen from enrollment where game=?", (g["id"],)
                ).fetchone()
                if (
                    not row
                    or any(row[k] != g[k] for k in ("state", "revision", "frozen"))
                    or (not current.auto and row["state"] != "authorized")
                ):
                    continue
                frozen, sha, error, table = prepared[g["frozen"]]
                if error:
                    c.execute(
                        "update enrollment set problem=?,changed=?,frozen=?,state=case when state='waiting' then 'pending' else state end where game=?",
                        (error, now(), frozen.model_dump_json(), g["id"]),
                    )
                    continue
                jobs.enqueue(c, g, frozen, 2 if g["state"] == "authorized" else 5, sha=sha, table=table)
        if len(batch) < 128 or all(v[2] for v in prepared.values()):
            return


def overview(c, s, table=None):
    counts: Counter[str] = Counter()
    pending = 0
    try:
        sha = verify(s.engine)
    except (ValueError, OSError):
        sha = None
    active_policy = policy.policy(s)
    for row in c.execute(
        """select e.state,e.problem,j.status,g.total,g.rated,a.status active_status,j.config
      from games g join enrollment e on e.game=g.id left join jobs j on j.id=e.requested
      left join jobs a on a.id=g.active where g.owner=?""",
        (s.owner,),
    ):
        state = row["state"]
        if state in ("historical", "manual", "waiting"):
            counts["backlog"] += 1
            pending += row["total"]
        if row["rated"] is None:
            continue
        counts["eligible"] += 1
        if row["active_status"] == "completed":
            counts["available"] += 1
        if row["problem"]:
            state = "blocked"
        elif state == "scheduled":
            state = row["status"] or "pending"
        if state == "completed":
            cfg = load(row["config"])
            counts["profile:" + cfg["settings"]["preset"]] += 1
            if cfg["settings"]["preset"] == s.preset and cfg["nodes"] == s.nodes:
                counts["samePreset"] += 1
                if (
                    cfg.get("policy") == active_policy
                    and cfg["sha"] == sha
                    and all(cfg["settings"].get(k) == getattr(s, k) for k in ("threads", "hash"))
                    and cfg.get("tables") == table
                ):
                    counts["compatible"] += 1
        counts[state] += 1
    return {**counts, "backlogPlies": pending}
