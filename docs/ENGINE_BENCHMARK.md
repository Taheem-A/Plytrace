# Native Stockfish 19 measurement · 2026-12-23

Run `.venv\Scripts\python.exe -m scripts.quality_benchmark` from the repository. The [fixed synthetic positions](../scripts/quality_benchmark.py) cover a quiet opening, an Evans Gambit, a complex Sicilian and a pawn ending. No personal data or service is needed.

Windows x64, 24 logical CPUs detected. Four CPU threads, 256 MiB hash, embedded nn-1a298aa575a0.nnue, UCI_ShowWDL on, no tables or additional time cap. Executable SHA-256 `45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0`. Every row is a new unrestricted single-PV search, including a fresh game marker. Targets match the base profiles or additional passes. These timings exclude engine startup. The engine reports NPS. Wall time includes Python overhead.

| Case | Target | Delivered | Depth / selective | Wall s | NPS | Preferred | White cp | W/D/L | Final report |
|---|---:|---:|---:|---:|---:|---|---:|---|---|
| quiet | 300,000 | 301,466 | 16 / 22 | 0.083 | 4,306,657 | Bd3 | 16 | 34/956/10 | unbounded |
| quiet | 1,500,000 | 1,500,729 | 22 / 31 | 0.354 | 4,440,026 | Bd3 | 12 | 30/959/11 | unbounded |
| quiet | 10,000,000 | 10,000,467 | 27 / 38 | 2.514 | 4,003,389 | Nbd2 | 5 | 22/963/15 | unbounded |
| quiet | 30,000,000 | 30,002,037 | 34 / 44 | 7.752 | 3,878,737 | b3 | 6 | 24/962/14 | unbounded |
| tactical | 300,000 | 300,601 | 14 / 24 | 0.081 | 4,420,602 | Qb3 | -8 | 12/966/22 | bound |
| tactical | 1,500,000 | 1,500,530 | 18 / 35 | 0.363 | 4,287,228 | Qb3 | 11 | 26/964/10 | unbounded |
| tactical | 10,000,000 | 10,002,922 | 24 / 58 | 2.556 | 3,936,608 | Qb3 | 11 | 25/965/10 | unbounded |
| tactical | 30,000,000 | 30,000,162 | 33 / 59 | 9.598 | 3,131,214 | Qb3 | 0 | 16/968/16 | unbounded |
| tactical | 50,000,000 | 50,000,039 | 33 / 54 | 18.847 | 2,656,609 | Qb3 | 7 | 21/967/12 | unbounded |
| complex | 300,000 | 301,462 | 13 / 23 | 0.191 | 1,849,460 | Bd3 | 36 | 67/929/4 | bound |
| complex | 1,500,000 | 1,502,027 | 18 / 40 | 0.941 | 1,657,866 | g4 | 55 | 134/864/2 | unbounded |
| complex | 10,000,000 | 10,000,452 | 24 / 63 | 4.499 | 2,236,737 | g4 | 34 | 62/934/4 | unbounded |
| complex | 30,000,000 | 30,002,152 | 28 / 50 | 12.646 | 2,377,161 | g4 | 32 | 57/939/4 | bound |
| endgame | 300,000 | 300,104 | 25 / 27 | 0.082 | 5,359,000 | Ke4 | 0 | 4/992/4 | unbounded |
| endgame | 1,500,000 | 1,501,615 | 37 / 35 | 0.351 | 4,634,614 | Ke4 | 0 | 4/992/4 | unbounded |
| endgame | 10,000,000 | 10,000,347 | 52 / 75 | 1.666 | 6,116,420 | f5 | 0 | 4/992/4 | unbounded |
| endgame | 30,000,000 | 30,002,590 | 64 / 34 | 6.127 | 4,920,070 | Ke4 | 0 | 4/992/4 | unbounded |

All 17 calls reached target, with 217,219,702 nodes in 68.651 s of summed wall time. Three final reports carried bounds. Qb3 stayed preferred across five budgets, while each other position changed moves at least once. A single multithreaded run per position and target cannot establish strength gains, reproducibility or a reliable archive ETA. Engine load, available power, position and refinements change duration.

The separate native paired test compared 1.a3 against unrestricted play from the initial position. One observed run delivered 10,001,468 and 10,000,144 nodes, then 30,000,966 and 30,000,850, plus a MultiPV search. Total recorded work was 90,004,301 nodes in 37.0436 s. The test checks both actual initial budgets and legal replay. Follow-up decisions can vary with the engine reports. A separate 100M target was deliberately stopped and the engine accepted the next request. This was a cancellation check.
