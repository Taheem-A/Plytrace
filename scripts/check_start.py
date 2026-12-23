"""Run a real loopback startup, wait for initial work and close cleanly."""

import os
import threading
import time

import httpx
import uvicorn


def check():
    port = int(os.environ.get("PLYTRACE_PORT", "8765"))
    server = uvicorn.Server(
        uvicorn.Config("backend.app:app", host="127.0.0.1", port=port, access_log=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Could not start. Check the port and data directory.")
            time.sleep(0.1)
        if not server.started:
            raise TimeoutError("Startup timed out")
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
            assert "Plytrace" in client.get("/").raise_for_status().text
            start = time.monotonic()
            peak = 0.0
            while time.monotonic() - start < 600:
                t = time.monotonic()
                state = client.get("/api/status").raise_for_status().json()
                games = client.get("/api/games").raise_for_status().json()
                peak = max(peak, time.monotonic() - t)
                q = state["queue"]
                if (
                    time.monotonic() - start > 2
                    and not state["sync"]["busy"]
                    and not any(j["status"] in ("running", "queued") for j in q)
                ):
                    break
                time.sleep(1)
            print(
                "Games",
                games["total"],
                "Engine",
                state["engine"].get("name"),
                "Jobs",
                [(j["status"], j["done"], j["total"]) for j in q],
                "Exercises",
                state["exercises"],
                "Peak paired HTTP read seconds",
                peak,
            )
            print("Sync error", state["sync"]["error"])
            assert not any(j["status"] in ("running", "queued", "failed", "partial") for j in q)
    finally:
        server.should_exit = True
        thread.join(15)
        if thread.is_alive():
            raise TimeoutError("Shutdown timed out")


if __name__ == "__main__":
    check()
