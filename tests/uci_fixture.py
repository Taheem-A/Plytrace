"""Controlled child used by the protocol tests. No executable or network binary bundled."""

import sys

hung = False
for raw in sys.stdin:
    cmd = raw.strip()
    if cmd == "uci":
        print("id name Lc0 fixture")
        print("option name Backend type combo default blas var blas var fixture_gpu")
        print("option name WeightsFile type string default <empty>")
        print("option name UCI_ShowWDL type check default false")
        print("uciok", flush=True)
    elif cmd == "isready":
        print("readyok", flush=True)
    elif cmd.startswith("go "):
        restricted = "searchmoves" in cmd
        move = cmd.split("searchmoves ")[-1].split()[0] if restricted else "d2d4"
        wdl = "100 300 600" if restricted else "600 300 100"
        print("info depth 10 nodes 5000 time 75 score cp 10 wdl " + wdl + " pv " + move, flush=True)
        hung = "nodes 8888" in cmd
        if "nodes 9999" not in cmd and not hung:
            print("bestmove " + move, flush=True)
    elif cmd == "stop" and not hung:
        print("bestmove d2d4", flush=True)
    elif cmd == "quit":
        break
