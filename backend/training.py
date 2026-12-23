from .classify import classify
from .db import dump, insert, load, now, one, rows, settings
from .engine import root


def create(c, g, job, i, r):
    ps = load(g["plies"])
    p = ps[i]
    r = classify(ps, i, r)
    if g["side"] != p["side"] or r["loss"] is None:
        return
    mate = any("mate" in t for t in r["tags"])
    if r["loss"] <= 0.05 and not mate:
        return
    if r["best"]["e"] < 0.05 and not mate:
        return
    goal = (
        "Find the forced mate"
        if "Lost forced mate" in r["tags"]
        else "Avoid forced mate"
        if mate
        else "Find a strong move"
    )
    c.execute(
        """insert into puzzles(owner,history,goal,job,ply,due,impact) values(?,?,?,?,?,?,?)
 on conflict(owner,history,goal) do update set job=excluded.job,ply=excluded.ply,impact=excluded.impact""",
        (g["owner"], p["history"], goal, job, i, now(), r["loss"] + int(mate)),
    )


ACTIVE = """ from puzzles p join jobs j on p.job=j.id join games g on g.id=j.game
 join results r on r.job=j.id and r.ply=p.ply where p.owner=? and j.id=g.active and j.status!='stale' """


def due(c):
    return rows(
        c,
        "select p.id,p.goal,p.stage,p.due,g.opponent,g.date,(select accepted from attempts a where a.puzzle=p.id order by a.id desc limit 1) last"
        + ACTIVE
        + "order by (p.due<=?) desc,p.impact desc,p.due",
        settings(c).owner,
        now(),
    )


def puzzle(c, pid):
    d = one(
        c,
        "select p.*,g.start,g.plies,g.id game,r.data,j.config" + ACTIVE + "and p.id=?",
        settings(c).owner,
        pid,
    )
    b = root(d, d["ply"])
    return d, b


def grade(goal, r):
    if r["loss"] is None:
        return None
    if goal == "Find the forced mate":
        return (r["played"]["mate"] or 0) > 0
    return r["loss"] <= 0.02 and (r["played"]["mate"] or 0) >= 0


def record(c, d, answer, reveal, r=None):
    original = load(d["data"])
    ok = False if reveal else grade(d["goal"], r)
    if not reveal and d["goal"] == "Find the forced mate" and (r["best"]["mate"] or 0) <= 0:
        ok = None
    if not reveal and d["goal"] == "Avoid forced mate" and (r["best"]["mate"] or 0) < 0:
        ok = None
    if ok is None:
        return {"unavailable": "Unstable comparison. This attempt was not graded."}
    stage = min(5, d["stage"] + 1) if ok else 0
    due_at = now() + ([0, 1, 3, 7, 14, 30][stage] * 86400 if stage else 600)
    insert(
        c,
        "attempts",
        puzzle=d["id"],
        at=now(),
        revealed=reveal,
        answer=answer,
        accepted=ok,
        evidence=dump({"job": d["job"], "result": r or original}),
    )
    c.execute("update puzzles set stage=?,due=? where id=?", (stage, due_at, d["id"]))
    return {
        "accepted": ok,
        "revealed": reveal,
        "solution": (r or original)["best"],
        "played": r["played"] if r else None,
        "due": due_at,
        "game": d["game"],
        "ply": d["ply"],
    }
