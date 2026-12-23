"""Operate only on the isolated live smoke database."""

import json
import os
import statistics
import time
from pathlib import Path

import psutil

from backend import db, jobs

db.HOME = Path(".local/smoke").resolve()
with db.db(True) as c:
    g = db.one(
        c,
        "select * from games where pool='rapid' and total between 48 and 90 and active is null order by ended desc limit 1",
    )
    s = db.Settings(sync=False)
    jid = jobs.enqueue(c, g, s)
    print(g["total"], "plies", flush=True)
proc = psutil.Process(os.getpid())
w = jobs.Worker()
w.thread.start()
start = time.monotonic()
rss = cpu = 0
reads = []
restarted = False
while True:
    time.sleep(0.1)
    t = time.monotonic()
    with db.db() as c:
        j = db.one(c, "select * from jobs where id=?", jid)
        db.rows(c, "select id,date,opening,opponent from games order by date desc limit 30")
    reads.append((time.monotonic() - t) * 1000)
    if j["status"] in ("completed", "failed", "partial"):
        break
    if not restarted and j["done"] >= 6:
        w.shutdown()
        with db.db() as c:
            print("restarting at", db.one(c, "select done from jobs where id=?", jid), flush=True)
        restarted = True
        w = jobs.Worker()
        w.thread.start()
    for p in proc.children(recursive=True):
        try:
            rss = max(rss, p.memory_info().rss)
            times = p.cpu_times()
            if not hasattr(w, "prev"):
                w.prev = 0
            total = times.user + times.system
            cpu += max(0, total - w.prev)
            w.prev = total
        except psutil.Error:
            pass
elapsed = time.monotonic() - start
w.shutdown()
with db.db() as c:
    results = [json.loads(row[0]) for row in c.execute("select data from results where job=?", (jid,))]
    nodes = 0
    for r in results:
        for pair in r["searches"]:
            nodes += pair["best"].get("interruptedBound", pair["best"])["nodes"]
            if pair["played"] != pair["best"]:
                nodes += pair["played"].get("interruptedBound", pair["played"])["nodes"]
        if r["alternatives"]:
            nodes += max(a["nodes"] for a in r["alternatives"])
    print(
        j["status"],
        j["done"],
        j["error"],
        len(results),
        sum(r["loss"] is not None for r in results),
        "scored",
    )
    print(
        "seconds",
        elapsed,
        "reported nodes",
        nodes,
        "nps",
        nodes / elapsed,
        "peak child MiB",
        rss / 2**20,
        "CPU cores",
        cpu / elapsed,
        "read median ms",
        statistics.median(reads),
        "max",
        max(reads),
    )
    print("puzzles", c.execute("select count(*) from puzzles").fetchone()[0])
