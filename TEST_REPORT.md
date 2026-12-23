# Plytrace release check

Executed locally on Windows x64 on December 22–23, 2026. The live check and the isolated fixtures used different SQLite directories. No personal games or exported files are in Git.

## Analysis Engine 2.0 · December 23

Baseline a8e7f3e passed 73 backend tests and 8 frontend tests on this machine. Before replacing latest-ten dispatch the new regression observed 10 jobs after two syncs in both the 12 and 112 game cases. Post-change cases cover 0, 1, 10, 12 and 112, repeated cached sync, conditional requests, durable month catch-up, unavailable engine restoration, opt-in history, profile/revision changes, pause, exclusion, cancellation, concurrent enqueue and fairness. A database built from migrations 001 and 002 with 132 games retained its paused job. Excluding one more and authorizing 130 scheduled all 130 across a restart and bounded batches.

### Data protection and migration

Took a SQLite online backup using a read-only connection. All migration work used disposable copies with no worker. Two opens of the updated database preserved the values in every pre-existing non-migration column of all ten data tables. Counts included 2,071 games and imports, 2,075 jobs, 1,941 results, 165 puzzles and 7 attempts. SQLite integrity and foreign-key checks passed. Thirty completed active reviews covered 1,915 decisions and 7,123 legally replayed saved lines. Annotated exports reproduced the mainline moves. There were 11 Standard and 19 Deep completed active reviews, 2,041 existing queued Deep reviews, one additional paused job and no unqueued historical games. No Quality or Exhaustive results were inferred. A separate copy returned all 2,071 games under Legacy and zero under either high-budget filter. Four local status calls with workers stopped took 0.097–0.184 seconds.

Use `.venv\Scripts\python.exe -m scripts.validate_upgrade path-to-backup.sqlite` on a standalone backup. The script copies that file to a fresh directory. Keep personal backups and logs private. The normal `.\start.ps1 -Check` test used PLYTRACE_OFFLINE=1, a new directory, port 18796 and zero games. It detected Stockfish 19 and shut down cleanly.

### Native and simulated evidence

- [Measured benchmark and exact corpus](docs/ENGINE_BENCHMARK.md) cover 17 unrestricted calls, 217,219,702 nodes and 68.651 seconds summed wall time through 50M. A real Quality matched pair, legal line checks, cooperative stop of a 100M target, subsequent reuse, process kill/restart and atomic upgrade selection were exercised with the trusted local binary. No full 100M completion or archive-wide analysis was required for those measurements.
- Deterministic tests cover 45/60-second boundary behavior with controlled ages, stale generations, partial and bound reports, asymmetric work, iteration changes and rechecks at the classifier bands. A controlled UCI subprocess ignored stop. The first test exposed a cleanup error obscuring timeout. The final implementation preserves the timeout and confirms child exit after the four-second fallback.
- No authorized Lc0 build or network was installed. A controlled subprocess used the real python-chess UCI transport for option discovery, WDL, restricted roots, limitations, job isolation, cancellation and retry. The browser's ready and failure states used fixture responses. GPU attribution logic was tested with synthetic samples. No native Lc0 performance or GPU acceleration was demonstrated. Syzygy used synthetic manifest and probe fixtures covering header, trust, rule context, successor perspective, missing DTZ, cursed/blessed outcomes and terminal positions. No real table files were available. No engine, driver, weights or tables were installed.
- All network sync tests used fixtures. The browser used the production bundle and an offline temporary service. Desktop geometry checks ran at 1920×1080, 1440×900, 1366×768 and 1280×720 with 1024×820 and 390×844 compact checks. The initial 720px turning point overflow was fixed by moving history below the overview. The walkthrough exercises settings bounds, live targets and delivery, an active Standard review during Quality work, pause/resume/cancel, board navigation, marks, line playback, stale responses, Practice and export. Equality checks cover saved scores, statistics, notes, PGN and plies after cancellation. Failed primary activation was checked at backend level.

[Engine settings](docs/screenshots/fixture-engine-settings.png) · [Live queue](docs/screenshots/fixture-engine-queue.png) · [Upgrade](docs/screenshots/fixture-upgrade.png) · [Simulated verification](docs/screenshots/fixture-mock-verification.png). Only the settings screenshot masks the temporary local storage path.

### Verification commands

From the project root, run `.\verify.ps1`. Windows x64 with Python 3.14 and python-chess 2.0.0 passed Ruff, mypy on 19 source files and 107 pytest cases with zero skipped in 130.89 s on the final backend run. Node 24 passed ESLint, 8 Vitest cases across 2 files, TypeScript and the Vite production build. The one Python warning concerns the Starlette TestClient httpx transition. Rolldown emitted two nonfatal lucide-react module directive warnings. The full script exited 0, including the production walkthrough in Chrome 159.0.8154.113 with real Stockfish 19. Run `.venv\Scripts\python.exe -m scripts.quality_benchmark` separately to repeat the four-position measurement.

## Review Studio refinement, December 23

The refinement started from e3cc6e3. The baseline used the already-running local server, with no restart. The existing 177-ply review required 1,495 CSS pixels of page height at 1440×900. Baseline screenshots and the consistent SQLite backup are private, ignored files under .local.

| Viewport | Page height after changes | Board edge | Studio layout |
|---|---:|---:|---|
| 1920×1080 | 1080 | 746 | Three columns |
| 1440×900 | 900 | 566 | Three columns |
| 1366×768 | 768 | 448 | Three columns |
| 1280×720 | 720 | 400 | Three columns |
| 1024×768 | 768 | 436 | Two columns with contained scrolling |
| 390×844 | 1438 | 366 | Stacked with Moves / Details |

These dimensions came from the new production bundle in headless Chrome, using a temporary copy of a finished imported game. After the sizing changes, the real game's Overview fit at all four wide sizes without scrolling the inspector. The independent move list was 3,558 px tall internally. Checked a move-specific link to ply 41, visibility of ply 177 and return to the original board. The browser run used a temporary loopback port with sync and auto-analysis disabled. One thread and a 32 MiB hash kept work bounded. Across three observations a fresh 100,000-node-target Na3 branch took 0.47–0.65 seconds of worker elapsed time and 1.43–1.98 seconds from beginning the two clicks to the browser detecting completion. These are individual local observations, including debounce and polling, with no backlog wait. A busy worker can take longer.

The snapshot held 2,070 games, 1,066 saved results, 13 completed jobs and one paused job. Content hashes for games, all non-branch jobs and results, puzzles and attempts matched before and after the branch on the copy. Read-only audit of 12 completed **active** reviews checked 1,049 plies, 2,838 legal search lines and 12 annotated PGN round trips. The 2.0 interpretation reported 34 unclassified decisions and 19 forced decisions. No old label names entered the overview. Existing exercise history and the paused job remained intact.

The refinement suite uses the same `./verify.ps1` workflow. Ruff, mypy, 73 pytest cases, ESLint, 8 Vitest cases, strict TypeScript, Vite production build and Chrome 159.0.8154.113 passed. The interactive test uses actual Stockfish, including a Standard review, a branch preview and a separate Deep branch. Checks include hovering and keyboard navigation, viewport bounds, ratings, count drill-down, insufficient samples, both knight bends and reversal, pointer cancellation and off-board release, flip, reduced motion, castling, en passant, underpromotion, evidence switching, a delayed branch response released after returning to the game, and the existing practice and export flows. Synthetic search budgets exercise exceptional labels independently from live engine tests. These fixtures validate predicates, not their population frequency or human calibration.

[Overview](docs/screenshots/fixture-overview.png) · [Decision](docs/screenshots/fixture-decision.png) · [Explanation](docs/screenshots/fixture-explanation.png) · [Variation](docs/screenshots/fixture-variation.png)

## Original release verification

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
