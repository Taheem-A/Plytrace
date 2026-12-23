# Local architecture

## Runtime

The React client uses a hash route and same-origin JSON requests. FastAPI serves Vite's production assets. The Python CLI binds IPv4 loopback. A startup file lock covers the whole process and prevents duplicate workers for a data folder. Use one Uvicorn process, no auto-reloader. No browser credentials, client API keys, remote fonts, external analytics, arbitrary URL requests or FEN evaluation route.

- **backend/db.py** owns configuration, the data directory, ordered SQL migrations, parameters and connection lifetimes. Each connection enables foreign keys with a ten-second busy timeout. WAL permits concurrent reads. Writers use BEGIN IMMEDIATE and commit or roll back together.
- **backend/ingest.py** keeps the submitted text and headers, replayed SAN, UCI, before and after FEN, clock, terminal reason and incremental root-history hash. Mainline records are ordered JSON arrays on a game row. History includes initial FEN plus all preceding UCI moves. A verified source URL and a strong timed fingerprint are distinct identities. Identical low-information records are flagged for review. Each imported revision preserves the PGN and provider metadata in imports.
- **backend/sync.py** has one scheduler and serial HTTPS requests. Profile and stats snapshots are independent. Validate monthly URLs before any request. Cache validators, checked times, eligibility, failures and compact payloads persist across restarts. Requests use 15-second HTTP timeouts, three tries for transient problems, exponential delay with jitter, a 30-minute scheduling floor and a 12-hour fallback without max-age. Honor Retry-After for 429 or 5xx. Resume history by requesting all again. Already fresh months have cached counts, so their bodies need not be fetched.
- **backend/jobs.py** stores analysis run configuration and queue state in the same jobs row. Key material includes game, revision, engine digest, resources, preset and budget, method version, target index and optional verification move. Jobs are claimed by priority inside a write transaction. The worker leaves the transaction before UCI work. Checkpoint, result JSON and exercise update commit together. The worker can switch priorities at the next decision. Cancellation discards in-flight work if observed before commit. Pausing preserves a completed decision. One retry precedes a failed or partial state. Reopening requeues running work. New profiles keep old results separate. A changed source revision invalidates its analyses.
- **backend/engine.py** launches only a digest-verified native executable by argv, configures UCI, checks WDL and a legal test line, and owns the subprocess. Each search uses a fresh UCI game identifier. A 45-second search ceiling and 60-second watchdog bound difficult queries. Shutdown first asks the worker to finish, then closes only its own engine transport. Scope is local single-user study. Protect the machine, data directory and binaries against other local processes.
- **backend/training.py** derives one-step puzzles from active personal decisions. History and goal form the per-owner uniqueness key. Attempts store timing, answer, reveal status, acceptance and analysis evidence. The exercise response has the position, side, legal choices and objective only. A fresh alternate verification runs as a high priority job and results are reused.
- **backend/reports.py** handles filters, coverage, selected active result sets, annotated PGN and aggregate statistics. Compact aggregates retain label, loss and cp loss instead of every PV in memory. The library requests 30 records per page.
- **backend/app.py** exposes the service. It rejects foreign hosts, cross-site origins and mutations without the custom header and JSON request. The production shell sets no-store, frame, MIME, referrer and content security headers. Vite proxies /api in development. The server treats text as data. React renders comments via text nodes. ZIP paths use numeric IDs. Backups use SQLite's online backup API.
- **frontend/src** separates the typed data client, SVG board, library and importer, review and timeline, practice and charts, operations and navigation. Browser legality assists guessing and study input. The server replays branches and verifies exercise moves. Themes are stored locally in the browser.

## Service map

| Route under /api | Work |
|---|---|
| GET status, POST settings, probe, sync | Read queue/engine/storage and cache state, switch profile, test engine, request eligible archives |
| POST import | Explicit confirmation, optional study fallback and per-record feedback |
| GET games, games/{id}, games/{id}/pgn | Filter, read, export raw or annotated PGN |
| POST games/{id}, games/{id}/line | Save notes/status, replay a bounded variation from an accepted decision |
| POST queue, jobs/{id}/{action} | Queue reviews or a position check, pause, resume, prioritize, retry and cancel |
| POST games/{id}/explore | Validate a completed anchor and ordered branch, deduplicate a preview or deep job |
| GET focus/{id}, analytics | Owner-scoped deep or branch result, filtered insights |
| GET practice, practice/{id}, check/{id} | Due order, blinded board and verification state |
| POST practice/{id} | Submit one legal move or explicitly reveal |
| GET export/backup, export/personal | All-profile SQLite snapshot or current-profile ZIP |

Ply indices in API paths, results and exercise sources are zero based. Recorded move numbers come from the chess position, including nonstandard starting move numbers.

## Limits

Mutation body limit 6 MB. Manual import accepts up to 5 million characters, 500 header-delimited games, 300,000 characters per game, 1,000 mainline half-moves, 3,000 variation moves and nesting 24. A line request allows a prefix of 64 moves and 128 illustrative moves. Each playable variation allows 64 moves. An anchor is the number of mainline half-moves already played, including zero or the full length of a game that did not end on a terminal board. Branch jobs include the complete path, resource settings, numerical version and classifier version in their cache identity. They use the same worker and never become the active review. Up to six queued or running branches can wait for a turn. The frontend debounces by 160 ms, polls at 400 ms and ignores results for superseded requests. An existing search may finish after navigation. Durable branch cache entries stay in SQLite and backups. They do not appear in the review queue, PGN exports, exercises or analytics. Monthly JSON is limited to 32 MB and 10,000 entries. Auto-analysis is limited to the newest ten on sync. Manual bulk requests support 500 IDs or explicitly confirmed unqueued history. The queue view shows the first 200 jobs with running and pending work first. All processing uses local CPU, disk and memory.

## Validation

Regular tests and browser fixtures create temporary databases and never request public games. scripts/live.py is a separate optional smoke with auto-analysis off. Set PLYTRACE_SMOKE to a new isolated study directory to keep that run. scripts/benchmark.py expects .local/smoke and selects one unqueued rapid game. scripts/audit.py checks the configured study in SQLite read-only mode. It replays each completed active game and every displayed search line, verifies SAN, UCI, stored position, loss and history consistency, and round-trips annotated PGNs. These checks establish internal consistency, not optimal play.
