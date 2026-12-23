import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "backend.app:app",
        host="127.0.0.1",
        port=int(os.getenv("PLYTRACE_PORT", "8765")),
        access_log=False,
        log_level="info",
    )
