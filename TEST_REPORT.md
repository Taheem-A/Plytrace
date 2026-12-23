# Plytrace release check

Executed locally on Windows x64 on December 22–23, 2026. The live check and the isolated fixtures used different SQLite directories. No personal games or exported files are in Git.

## Reproduction and results

| Check | Result |
|---|---|
| .\setup.ps1 | Passed on the prepared checkout. Reinstalled npm dependencies with npm ci, verified locked Python packages and tested the engine. Initial dependency acquisition and SHA verification also succeeded. |
| .\verify.ps1 | Exit 0. Ruff clean, mypy clean on 10 backend modules, 58 pytest tests passed, ESLint clean, 4 Vitest tests passed, strict TypeScript and Vite production build passed. No failed or skipped tests. |
| .venv\Scripts\python.exe -m pip check | Passed. No broken requirements. |
| .venv\Scripts\python.exe -m tests.e2e.walk | Passed on headless Chrome 159.0.8154.113. Actual production assets and Stockfish 19, Standard search with one thread and 32 MiB for repeatability. |
| .\start.ps1 -Check | After the terminal-line fix and retry, passed with 40 games, 10/10 finished jobs, 66 exercises and clean loopback shutdown. |
| .venv\Scripts\python.exe -m scripts.audit | Read-only SQLite integrity and foreign key checks passed. Replayed 900 plies, 2,258 line entries including reused lines, and 10 annotated PGNs. No mainline changes or illegal continuations. |

The suite covers result contradictions, malformed SAN, underpromotion, castling, en passant, stalemate, mate and repetition, defensive headers, payload limits, scoped queries, WDL and POV, matched roots, confidence rules, repetition scheduling, profile switching, SQLite backup opened separately, duplicate job races, rollback, process death, retry and engine absence. Mocked HTTP includes archive rollover, cache reuse, 304, 404, 429, transient failures, variants and malformed data. The browser run covers invalid and multi-game PGN, Black orientation, keyboard navigation, a real tactical error, branch preview, guess and reveal, notes across reload, annotated download, exercise attempt, retry, reveal, analytics, library and inbox. The browser failure screens use intercepted status responses. Backend tests independently simulate missing files and provider failures.

Non-failing diagnostics include a Starlette TestClient warning about future HTTPX support, two Vite warnings for Lucide's client directives and an occasional python-chess terminated-future diagnostic when the test intentionally kills the worker's own engine. The replacement subprocess finished the job and its shutdown was checked.

## Live public archive

On 2026-12-23 at 04:19:32–33 UTC, a serial, read-only smoke for LeShuriken1 returned HTTP 200 for profile, stats, archive index and December 2026 JSON. The index contained 36 months. The latest month supplied 40 games, 26 rapid, 10 blitz and 4 bullet. No skips. Reused these records and freshness metadata to initialize the new local study folder. Older months and backlog analysis remain opt-in.

The default first ten reviews spanned 900 half-moves for both players. 852 counted toward Move Quality, 18 were forced and 30 remained unclassified. The first pass stopped one job at 112/176 because Stockfish continued beyond an automatic insufficient-material draw. Reproduced the failure, stopped PVs at the first exact outcome, added a regression test and verified retry from 112 without dropping earlier decisions. The audit found 14 truncated continuation entries. The first run's slowest sampled sequential status and library HTTP pair took 415 ms during concurrent local work. The recovery run's peak was 38 ms. These are samples, not latency guarantees.

## Measured engine work

Run with scripts/benchmark.py on isolated real rapid games, 4 CPU threads, 256 MiB hash, Stockfish 19, NNUE nn-1a298aa575a0.nnue and Standard budgets. Wall time includes initialization, a worker shutdown after seven committed plies and restart, and 100 ms sampling. Counts use engine-reported nodes, count reused lines once and use the largest MultiPV node report once per candidate search. They exclude calibration searches and can differ from exact work. CPU is sampled child CPU seconds divided by wall time. Memory is sampled child RSS.

| Measurement | Initial run | Revised iteration handling |
|---|---:|---:|
| Plies completed | 67/67 | 82/82 |
| Stable incl. forced | 56 | 81 |
| Wall seconds | 28.58 | 25.54 |
| Reported nodes | 92,200,334 | 70,950,864 |
| Approx. nodes / wall second | 3.23 M | 2.78 M |
| Peak child MiB | 567.0 | 567.1 |
| Average CPU cores | 3.33 | 3.18 |
| Median / max SQLite job + library read | 3.3 / 14.4 ms | 3.7 / 26.1 ms |

Different games and search paths make these observations unsuitable for measuring a speedup. They are not estimates of long-run performance.

## Visual evidence

The following production screenshots contain **synthetic fixture games only** with actual engine results. Inspected the large, compact and dark layouts. The walkthrough checks page overflow and the pre-attempt absence of engine lines, arrows and the evaluation meter.

[Studio](docs/screenshots/fixture-studio.png) · [Compact 390 px](docs/screenshots/fixture-compact.png) · [Dark 1024 px](docs/screenshots/fixture-dark.png) · [Library](docs/screenshots/fixture-library.png) · [Practice](docs/screenshots/fixture-practice.png) · [Insights](docs/screenshots/fixture-insights.png) · [Inbox](docs/screenshots/fixture-inbox.png)

## Boundaries

Only Windows x64 and Chrome were exercised. No live all-history run, physical mobile test, screen reader certification, sustained multi-thousand-game load test or comparison against another engine was performed. Move Quality, game phase, event tags and alternative acceptance are versioned heuristics. The engine cannot determine whether a manually supplied resignation was genuine. The app requires positive confirmation and terminal PGN evidence.
