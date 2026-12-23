import httpx
import pytest

from backend import db, sync

from .fixtures import PLAYER, archive

S = db.Settings(auto=False)
URL = sync.base(PLAYER)
A = URL + "/games/archives"
FIRST = URL + "/games/2025/05"
NEXT = URL + "/games/2025/06"


def test_months_cache_rollover():
    calls = []
    old = URL + "/games/2024/09"
    archives = [old, FIRST]

    def handler(req):
        u = str(req.url)
        calls.append(u)
        if req.headers.get("if-none-match") and u != A:
            assert req.headers["if-modified-since"] == "x"
            return httpx.Response(304)
        bad = dict(archive(), rules="crazyhouse", url="x")
        return httpx.Response(
            200,
            headers={"ETag": "abc", "Last-Modified": "x", "Cache-Control": "max-age=7200"},
            json={
                URL: {"username": "LeShuriken1"},
                A: {"archives": archives},
                FIRST: {"games": [bad, archive()]},
                NEXT: {"games": []},
                old: {"games": []},
            }.get(u, {}),
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert sync.sync(S, client) == 1 and calls == [URL, URL + "/stats", A, FIRST]
        assert sync.sync(S, client) == 0 and len(calls) == 4
        with db.db(True) as c:
            assert sync.status(c, S)["next"] > db.now() + 7100
            assert sync.status(c, S)["skipped"][0]["n"] == 1
            c.execute("update cache set next=0")
        archives.insert(0, NEXT)
        assert sync.sync(S, client) == 0
        assert calls[-2:] == [NEXT, FIRST]
        sync.sync(S, client, history=True)
        assert calls[-1] == old
        with db.db() as c:
            assert c.execute("select count(*) from games").fetchone()[0] == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://api.chess.com/player/me",
        "https://evil.invalid",
        "https://api.chess.com.evil/player/a",
        FIRST + "?x",
        FIRST + "/pgn",
        FIRST[:-2] + "13",
    ],
)
def test_url_rejection(url):
    with pytest.raises(ValueError):
        sync.months(PLAYER, {"archives": [url]})


@pytest.mark.parametrize("code", [404, 429, 500, 200, 0])
def test_errors(code):
    calls = []

    def handle(req):
        calls.append(req)
        if not code:
            raise httpx.ReadTimeout("offline")
        return httpx.Response(
            code, headers={"Retry-After": "3800"} if code == 429 else {}, content=b"oops"
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        for _ in range(2):
            with pytest.raises(ValueError):
                sync.fetch(client, URL, dict, wait=lambda _: None)
        assert len(calls) == (3 if code in (0, 500) else 1)
        with db.db() as c:
            item = sync.status(c, S)
            assert item["error"] and item["next"] >= db.now() + (3790 if code == 429 else 1700)


def test_recover_from_bad_month():
    n = 0

    def handle(req):
        nonlocal n
        n += 1
        return httpx.Response(200, json={"archives": [FIRST]} if n > 1 else {})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ValueError):
            sync.fetch(client, A, lambda x: sync.months(PLAYER, x))
        with db.db(True) as c:
            c.execute("update cache set next=0")
        assert sync.fetch(client, A, lambda x: sync.months(PLAYER, x)) == [FIRST]
