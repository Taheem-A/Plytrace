import io
import sqlite3
import time
import zipfile

from fastapi.testclient import TestClient

from backend import db
from backend.app import app

from .fixtures import FOOL


def test_service(tmp_path):
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        headers = {"X-Plytrace": "1"}

        def post(url, **args):
            return client.post("/api/" + url, headers=headers, json=args)

        assert client.get("/api/status", headers={"host": "external.invalid"}).status_code == 403
        assert client.post("/api/import", json={}).status_code == 403
        assert (
            client.post(
                "/api/import", json={}, headers={**headers, "origin": "https://evil.invalid"}
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/import", json={}, headers={**headers, "content-length": "6000001"}
            ).status_code
            == 413
        )
        assert post("import", text=FOOL, finished=False).status_code == 400
        assert post("import", text=FOOL, finished=1).status_code == 422
        raw = FOOL.replace("f3", "f3 {<script>alert(1)</script>}")
        assert post("import", text=raw, finished=True).json()[0]["id"] == 1
        assert client.get("/api/games/1/pgn").text == raw
        assert post("games/1/line", ply=0, moves=["a1a8"]).status_code == 400
        assert post("games/1/line", ply=2, moves=["g2g4", "d8h4"]).json()["san"][-1] == "Qh4#"
        assert post("games/1/line", ply=0, moves=["e2e4"], fen="custom").status_code == 422
        assert post("queue", ids=[1], fen="custom").status_code == 422
        assert post("settings", username="../bad").status_code == 422
        assert post("settings", engine="cmd.exe").status_code == 400
        assert post("games/1", notes="study", reviewed=True).status_code == 200
        dst = tmp_path / "restored.sqlite"
        dst.write_bytes(client.get("/api/export/backup").content)
        restore = sqlite3.connect(dst)
        assert restore.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert restore.execute("select notes from games").fetchone()[0] == "study"
        restore.close()
        data = client.get("/api/export/personal")
        assert zipfile.ZipFile(io.BytesIO(data.content)).read("1.pgn").decode() == raw
        assert post("settings", username="other", sync=False).status_code == 200
        assert client.get("/api/games").json()["total"] == 0
        assert client.get("/api/games/1").status_code == 400


def test_missing_engine():
    with db.db(True) as c:
        c.execute(
            "update settings set value=?",
            (db.Settings(sync=False, engine=str(db.HOME / "missing.exe")).model_dump_json(),),
        )
    with TestClient(app, base_url="http://localhost") as client:
        assert (
            client.post(
                "/api/import", headers={"x-plytrace": "1"}, json={"text": FOOL, "finished": True}
            ).status_code
            == 200
        )
        assert client.get("/api/games/1").json()["total"] == 4
        assert client.get("/api/status").json()["engine"]["error"]


def test_blinded_api():
    if not db.ENGINE.exists():
        import pytest

        pytest.skip("verified Stockfish required")
    with TestClient(app, base_url="http://localhost") as client:

        def post(url, **args):
            return client.post("/api/" + url, headers={"x-plytrace": "1"}, json=args).json()

        post("settings", sync=False, threads=1, hash=32)
        post("import", text=FOOL, finished=True)
        post("queue", ids=[1], preset="Preview")
        for _ in range(200):
            items = client.get("/api/practice").json()
            if items and items[0]["goal"] == "Avoid forced mate":
                break
            time.sleep(0.1)
        assert items[0]["goal"] == "Avoid forced mate"
        route = "practice/" + str(items[0]["id"])
        assert set(client.get("/api/" + route).json()) == {"fen", "side", "legal", "goal"}
        assert post(route, move="g2g4")["accepted"] is False
        r = post(route, reveal=True)
        assert post(route, move=r["solution"]["pv"][0])["accepted"]
        alt = next(m for m in ("e2e3", "d2d4", "e2e4") if m != r["solution"]["pv"][0])
        jid = post(route, move=alt)["checking"]
        for _ in range(200):
            if client.get("/api/check/" + str(jid)).json()["status"] == "completed":
                break
            time.sleep(0.1)
        out = post(route, move=alt)
        assert "accepted" in out or "unavailable" in out
