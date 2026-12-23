"""Serial PubAPI client. Only derived HTTPS paths can be requested."""

import email.utils
import random
import re
import sqlite3
import threading
import time

import httpx

from .coverage import reconcile
from .db import db, digest, dump, insert, load, now, rows, settings
from .ingest import ingest


def base(owner):
    return f"https://api.chess.com/pub/player/{owner}"


def months(owner, data):
    urls = data["archives"]
    if (
        not isinstance(urls, list)
        or len(urls) > 1000
        or not all(
            isinstance(u, str)
            and re.fullmatch(re.escape(base(owner)) + r"/games/20\d\d/(?:0[1-9]|1[0-2])", u)
            for u in urls
        )
    ):
        raise ValueError("Invalid archive URL list")
    return sorted(set(urls), reverse=True)


def delay(header):
    try:
        return max(0, int(header))
    except (ValueError, TypeError):
        try:
            return max(0, email.utils.parsedate_to_datetime(header).timestamp() - now())
        except (ValueError, TypeError, AttributeError, OverflowError):
            return 0


def fetch(client, url, consume, wait=time.sleep):
    with db() as c:
        old = c.execute("select * from cache where url=?", (url,)).fetchone()
    if old and old["next"] > now():
        if old["error"]:
            raise ValueError(old["error"])
        return load(old["payload"])
    headers = {}
    if old:
        if old["etag"]:
            headers["If-None-Match"] = old["etag"]
        if old["modified"]:
            headers["If-Modified-Since"] = old["modified"]
    backoff = 1800
    for attempt in range(3):
        try:
            with client.stream("GET", url, headers=headers) as r:
                if r.status_code == 429:
                    backoff = max(1800, delay(r.headers.get("retry-after")))
                    raise ValueError("HTTP 429 • rate limited")
                if r.status_code == 404:
                    raise ValueError("HTTP 404 • account or archive unavailable")
                if r.status_code >= 500:
                    retry = delay(r.headers.get("retry-after"))
                    if retry > 10:
                        backoff = max(backoff, retry)
                        raise ValueError(f"HTTP {r.status_code} • retry later")
                    raise httpx.ReadError(f"HTTP {r.status_code}")
                m = re.search(
                    r"(?:^|,)\s*max-age=(\d+)", r.headers.get("cache-control", ""), re.IGNORECASE
                )
                ttl = max(1800, int(m[1]) - int(r.headers.get("age", "0"))) if m else 43200
                if r.status_code == 304 and old and old["payload"]:
                    payload = load(old["payload"])
                elif r.status_code == 200:
                    data = bytearray()
                    for chunk in r.iter_bytes():
                        data.extend(chunk)
                        if len(data) > 32000000:
                            raise ValueError("Archive too large")
                    obj = load(data)
                    if not isinstance(obj, dict):
                        raise ValueError("Invalid response")
                    payload = consume(obj)
                else:
                    raise ValueError(f"HTTP {r.status_code} • public sync unavailable")

                def validator(k, col):
                    return r.headers.get(k) or (old[col] if old and r.status_code == 304 else None)

                with db(True) as c:
                    c.execute(
                        "insert or replace into cache values(?,?,?,?,?,?,?)",
                        (
                            url,
                            validator("etag", "etag"),
                            validator("last-modified", "modified"),
                            now(),
                            now() + ttl,
                            None,
                            dump(payload),
                        ),
                    )
                return payload
        except httpx.HTTPError as exc:
            error = f"Network unavailable • {exc}"[:200]
            if attempt < 2:
                wait(2**attempt + random.random() + locals().get("retry", 0))
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
            error = f"Sync failed • {exc}"[:200]
            break
    with db(True) as c:
        c.execute(
            "insert into cache(url,next,error) values(?,?,?) on conflict(url) do update set next=excluded.next,error=excluded.error",
            (url, now() + backoff, error),
        )
    raise ValueError(error)


def sync(s, client, history=False, stop=None):
    owner = s.owner
    prefix = base(owner)

    def snapshot(kind, obj):
        if kind == "profile" and str(obj.get("username", "")).lower() != owner:
            raise ValueError("Profile mismatch")
        with db(True) as c:
            insert(c, "snapshots", owner=owner, kind=kind, at=now(), data=dump(obj))
        return True

    fetch(client, prefix, lambda x: snapshot("profile", x))
    fetch(client, prefix + "/stats", lambda x: snapshot("stats", x))
    urls = fetch(client, prefix + "/games/archives", lambda x: months(owner, x))
    imported = []

    def month(x):
        entries = x["games"]
        if not isinstance(entries, list) or len(entries) > 10000:
            raise ValueError("Invalid games list")
        for a in entries:
            if stop and stop.is_set():
                raise InterruptedError()
            try:
                if not isinstance(a, dict) or not isinstance(a.get("pgn"), str):
                    raise TypeError("Missing PGN")
                with db(True) as c:
                    r = ingest(c, owner, a["pgn"], archive=a)
                if r["status"] != "Duplicate":
                    imported.append(r["id"])
            except (
                KeyError,
                ValueError,
                TypeError,
                AttributeError,
                IndexError,
                OverflowError,
                sqlite3.IntegrityError,
            ) as exc:
                with db(True) as c:
                    c.execute(
                        "insert or replace into skipped values(?,?,?,?)",
                        (
                            owner,
                            str(a.get("url") or digest(a)) if isinstance(a, dict) else digest(a),
                            now(),
                            str(exc)[:160],
                        ),
                    )
        return len(entries)

    with db(True) as c:
        mark = c.execute("select latest from frontier where owner=?", (owner,)).fetchone()
        latest = (
            mark[0]
            if mark
            else c.execute(
                "select max(url) from cache where checked is not null and url glob ?",
                (prefix + "/games/20??/??",),
            ).fetchone()[0]
        )
        if history:
            wanted = urls
        elif latest:
            wanted = [u for u in urls if u >= latest]
        else:
            wanted = urls[:1]
        if (
            len(urls) > 1
            and c.execute(
                "select 1 from cache where url=? and checked is not null", (urls[1],)
            ).fetchone()
        ):
            wanted.append(urls[1])
        c.executemany("insert or ignore into catchup values(?,?)", [(owner, u) for u in wanted])
        if urls:
            c.execute("insert or replace into frontier values(?,?)", (owner, max(latest or "", urls[0])))
        pending = [
            r[0] for r in c.execute("select url from catchup where owner=? order by url desc", (owner,))
        ]
    for url in months(owner, {"archives": pending}):
        if stop and stop.is_set():
            raise InterruptedError()
        with db() as c:
            if settings(c).owner != owner:
                return len(imported)
        fetch(client, url, month)
        with db(True) as c:
            c.execute("delete from catchup where owner=? and url=?", (owner, url))
    if s.auto:
        reconcile(4)
    return len(imported)


class Scheduler:
    def __init__(self):
        self.stop = threading.Event()
        self.trigger = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.busy = False
        self.history = False
        self.error = None

    def loop(self):
        while not self.stop.is_set():
            with db() as c:
                s = settings(c)
            if (s.sync or self.trigger.is_set()) and not self.stop.is_set():
                self.trigger.clear()
                self.busy = True
                self.error = None
                try:
                    with httpx.Client(
                        headers={"User-Agent": f"{s.agent} ({s.owner})"},
                        timeout=15,
                        follow_redirects=False,
                    ) as client:
                        sync(s, client, self.history, self.stop)
                except Exception as e:  # noqa: BLE001 - keep scheduler alive after provider errors
                    self.error = str(e)[:240]
                finally:
                    self.busy = self.history = False
            self.trigger.wait(1800)


def status(c, s):
    prefix = base(s.owner)
    archive = c.execute("select * from cache where url=?", (prefix + "/games/archives",)).fetchone()
    urls = load(archive["payload"]) if archive and archive["payload"] else []
    recent = rows(
        c,
        "select checked,next,error,url from cache where substr(url,1,?)=? order by next",
        len(prefix),
        prefix,
    )
    relevant = [
        r
        for r in recent
        if r["url"] in [prefix, prefix + "/stats", prefix + "/games/archives", *urls[:2]]
    ]
    last = next(
        (
            r["checked"]
            for r in relevant
            if r["url"] == (urls[0] if urls else prefix + "/games/archives")
        ),
        None,
    )
    return {
        "months": len(urls),
        "outstanding": c.execute("select count(*) from catchup where owner=?", (s.owner,)).fetchone()[0],
        "last": last,
        "next": min((r["next"] for r in relevant), default=None),
        "error": next((r["error"] for r in relevant if r["error"]), None),
        "skipped": rows(
            c, "select reason,count(*) n from skipped where owner=? group by reason", s.owner
        ),
    }
