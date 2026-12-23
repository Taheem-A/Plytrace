# Plytrace

Local, single-player chess study for **completed games only**. Use between games. Plytrace is independent and not affiliated with Chess.com. No subscriptions, logins, telemetry, cloud services or GPU required.

## Windows quick start

From the repository root in PowerShell, with 64-bit Python 3.14 and Node 24 installed, run the following commands. This checkout already has its local environment and built assets.

```powershell
.\setup.ps1
.\start.ps1
```

After setup, only **`.\start.ps1`** is needed. Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) after the startup message. Keep PowerShell open. Press **Ctrl+C there** to stop the app and engine. Closing the tab alone leaves the queue running. Reopening the app recovers interrupted reviews.

If PowerShell execution policy prevents running local scripts, the equivalent direct CLI is below. After setup only the last line is needed. This path leaves engine installation to you.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci --no-audit --no-fund
npm.cmd --prefix frontend run build
.venv\Scripts\python.exe -m backend
```

Setup uses a project-local virtual environment and npm lockfile. It can discover an installed nvm v24 under the user profile without changing system defaults. Keep the repository path stable. Moving it will require reselecting the engine and may require recreating the venv.

For an already running earlier version, finish it normally with Ctrl+C in its original terminal. The next launch loads the updated backend and its matching bundle in `frontend/dist/studio`. The existing Study-v1 folder, queue and reviews are reused. A refresh of the old service alone cannot load the new backend.

## First session

1. **Inbox** defaults to LeShuriken1. First sync fetches public profile, stats, monthly index and the latest available month. With automatic analysis on, every newly imported supported personal archive game is enrolled. Open **Analysis queue** to pause, prioritize, cancel or retry. Elapsed time counts completed analysis work, excluding idle time. Estimates use observed seconds per ply.
2. For immediate review, use [Chess.com's PGN export](https://support.chess.com/en/articles/8705305-how-do-i-get-a-pgn-of-my-game). Drop a UTF-8 file, choose one or paste games in **Import PGN**. Confirm all games have ended. Include terminal movetext and matching Result tag if present. Multi-game files should start each game with headers. Use SetUp "1" and a legal FEN header for a different start. A resignation or timeout need not end on a mating board. Check per-record feedback. If you were not a player, select study only. Weak identifiers can produce a possible-duplicate notice.
3. Open **Library**, select games and a preset, then Analyze. Imported manual games need this step or the studio’s Analyze game button. Manually supplied games have unknown rated status. In Insights select All ratings to include them.
4. **Review studio** opens on Overview with your color at the bottom. Pick a count or a breakdown cell to find matching moves. Moves clears filters, Decisions sorts by impact, and the bottom arrows jump between personal losses above 10% and mate events. Left/Right step, Home/End jump. The graph is always White POV. Compare before move shows teal preferred and violet played arrows. Show why steps through verified continuations. Guess move hides the evidence. Notes contains PGN exports, the source link and review status. See the [studio guide](docs/REVIEW_STUDIO.md) for gestures, hypothetical moves, scoring and limits.
5. **Practice** presents pre-decision positions. Select source and destination, choose promotion if needed, then submit. Unknown moves require a bounded verification. An unavailable comparison is ungraded. Due exercises come first, with early practice available. Open Insights to trace an event to its game or filter by opening.
6. **Settings** controls profile, engine, resources, public sync and backups. Save settings after edits. Changing username switches local collections and pauses the previous profile’s pending work. Switch back to recover it. Use Import all history intentionally. Analyze entire backlog is a separate, confirmed action and can take hours.

## Network and storage

Public sync is serial and cache-aware. A 30-minute scheduler honors freshness and rate limits, even for manual Sync. The [Published Data API](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it) may lag by 12 hours or more. The displayed next eligibility is the earliest cached recent endpoint, not a guarantee of fresh games. History imports can be repeated after interruption. The saved archive frontier and pending month list recover gaps after time offline, including year changes. Archived variants and incomplete records are skipped with reasons. Private games may require PGN export. A manual alternative is the documented monthly endpoint `https://api.chess.com/pub/player/leshuriken1/games/YYYY/MM/pgn`.

Disable automatic sync for offline study. On a **new** database, set `$env:PLYTRACE_OFFLINE='1'` before the first launch to default it off. Manual Sync and history import still initiate public requests. All fonts and chess assets are local. Source links open externally only when clicked. Follow the [fair play rules](https://www.chess.com/legal/fair-play).

Default Windows data lives under `%LOCALAPPDATA%\Plytrace\Study-v1`. Use `.\start.ps1 -DataDirectory C:\Chess\MyStudy -Port 8766` for a separate collection. The CLI honors PLYTRACE_DATA and PLYTRACE_PORT. See example.env for process variables. Do not put the SQLite database in a cloud-synced directory. Local data and exports are unencrypted.

### Backup, restore and fresh starts

Use **Settings → Full SQLite backup** for a consistent snapshot of all profiles, including attempts and jobs. Personal export creates a ZIP with the current profile’s original PGNs, game JSON, active reviews and attempts. Treat both files as private. To restore a trusted backup, stop the server and use a **new** directory. Keep the current data intact.

```powershell
$restore = Join-Path $HOME 'Plytrace-restored'
New-Item -ItemType Directory -Path $restore -ErrorAction Stop
Copy-Item -LiteralPath "$HOME\Downloads\plytrace-backup.sqlite" -Destination "$restore\study.sqlite" -ErrorAction Stop
.\start.ps1 -DataDirectory $restore
```

Check your library, notes and engine settings before adopting the restored folder. Continue passing the same data directory or set PLYTRACE_DATA. For a fresh start, point the app at an empty directory. There is no destructive reset button.

## Engine

On Windows x64 setup downloads the [official Stockfish 19 universal release](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19) to .tools and checks the archive digest before extraction, then checks the executable digest, UCI options, model and a real search. CPU only. See [notices](THIRD_PARTY_NOTICES.md) for pins. Use `.\setup.ps1 -SkipEngine` to build without a download. Playback, import, exports, stored reviews and cached practice remain available.

To use another compatible build, download from the [official releases](https://github.com/official-stockfish/Stockfish/releases), verify the release archive against its published digest, then extract locally. For a different binary set the following **only after independently verifying the distribution**.

```powershell
$env:PLYTRACE_TRUST_SHA256 = (Get-FileHash -LiteralPath 'C:\Chess\verified\stockfish.exe' -Algorithm SHA256).Hash
.\start.ps1
```

In Settings enter its absolute executable path, save, then Test engine. The trust variable must be present on later launches too. A path supplied by the browser alone cannot authorize a new binary. Keep NNUE resources with the build. Use matching hashes for resuming old jobs, or request a new profile. One worker uses four threads and 256 MiB hash by default, subject to detected limits. Low resource selects one thread, 64 MiB and Preview.

## Analysis Engine 2.0

A normal restart with `.\start.ps1` applies the forward migrations. There are no new package prerequisites. For a different checkout, rebuild the frontend once with `npm.cmd --prefix frontend run build`. Keep a full SQLite backup before upgrading. A real start resumes existing queued work, including any large queue created earlier. The migrations preserve old settings, paused jobs and reviews. Only use a separate data directory for tests.

- **Settings** keeps your existing selections. Try Quality for background work, Preview for variations, 6–8 CPU threads and 1024–2048 MiB hash when plugged in and other apps have headroom. This is a suggested starting point. Stockfish stays on CPU. The advanced settings cap threads at the smaller of 16 and logical CPUs minus one, and hash at the smaller of 4096 MiB and one eighth of detected memory, subject to minimums. The engine must also accept the settings.
- **Queue** shows coverage for personal archive games separately from manual PGNs. Analyze entire backlog includes all eligible unqueued personal games, including manual PGNs. Select a preset and confirm the count. Previously unqueued historical games require this opt-in or a manual request. Import all history fetches earlier months. Newly imported history is eligible for automatic analysis, so turn auto-analysis off before importing if you want to defer it. Turning it off suspends automatic dispatch of pending enrollments. Already queued jobs keep running. Missing primary engines leave durable pending or blocked records. Restore the trusted executable and allow a maintenance cycle, or explicitly choose a new analysis. Re-enabling auto covers new archive games imported while off.
- **Review Studio** keeps a completed review on screen until its replacement completes. Open Overview → Review history to select a completed version or exclude the game. Analyze includes it again. Pausing, canceling, or switching profiles does not discard finished phases. Retry or resume explicitly. The job target is per search. Work counts across completed phases omit time spent in discarded partial searches. An ETA extrapolates observed time per decision and can change considerably. See [policy and evidence](docs/ANALYSIS_METHODOLOGY.md) and the [native benchmark](docs/ENGINE_BENCHMARK.md).

### Optional offline resources

Leave these settings empty for normal Stockfish operation. Use absolute local paths without links or junctions. Keep files in a protected folder and do not replace them during a run. Independently verify publisher provenance, checksums and licenses before authorizing resources. A locally computed hash alone cannot establish authenticity. Pins are process environment variables that must be present on subsequent launches. No engine, network, table or driver is downloaded by enabling these settings.

**Syzygy**. Obtain trusted standard-chess WDL and DTZ files and their dependencies, starting with complete 3–5-piece sets. See the [python-chess guide and distribution references](https://python-chess.readthedocs.io/en/latest/syzygy.html). Check the distributor's published checksums with the specified algorithm. Put uncompressed .rtbw and .rtbz files together. Save the directory in Settings → Optional local engines & tables. Allow the first manifest scan to finish. Compare the inventory against your verified files. After verification copy the displayed manifest digest into `$env:PLYTRACE_SYZYGY_SHA256` and restart. A digest pins a sorted list of filenames and SHA-256 values. Files with bad names, headers or sizes fail validation. Recheck after changing a set. Missing dependencies or uncertain rule context can still prevent direct confirmation.

**Lc0**. Choose an [official release](https://github.com/LeelaChessZero/lc0/releases) compatible with existing hardware and libraries, plus an explicitly chosen [network](https://lczero.org/networks/). Check release digests where published. If you cannot establish trust, leave verification disabled. For independently verified files, set the two environment pins in the launch terminal.

```powershell
$env:PLYTRACE_LC0_SHA256 = (Get-FileHash -LiteralPath 'C:\Chess\Lc0\lc0.exe' -Algorithm SHA256).Hash
$env:PLYTRACE_WEIGHTS_SHA256 = (Get-FileHash -LiteralPath 'C:\Chess\Lc0\chosen.pb.gz' -Algorithm SHA256).Hash
.\start.ps1
```

Save those two paths, click **Inspect Lc0 backends**, select an advertised backend and save again. Inspection runs between decisions. Use a build advertising Backend choices and WeightsFile via UCI. [Backend names vary](https://lczero.org/play/flags/). The backend chooses its default device. CPU fallback is explicit. GPU compute is reported only with observed Windows compute activity for that process. Missing counters or short searches can leave acceleration unverified. Use **Verify with Lc0** on a scored mainline decision or analyzed variation. A fresh verification requires the configured files. Repeating a compatible request retrieves the saved evidence. The optional opinions also travel in the personal JSON ZIP. A failed optional job can be retried independently. No automatic all-game neural work is scheduled.

## Verification and troubleshooting

- Run `.\verify.ps1` after setup. It uses the installed Chrome headlessly and temporary databases. `.\start.ps1 -Check` is a separate **real startup** check, respecting current sync settings and waiting up to ten minutes for the queue before graceful shutdown. This can import and analyze games.
- Port already occupied? Use `.\start.ps1 -Port 8766` and open that port. A data directory is locked to one app instance. Stop the old instance before reusing it.
- Engine missing or changed? Recheck the verified path and digest. Retry failed jobs after a successful test. A cached HTTP error may remain visible until its retry window. Use PGN while waiting.
- Development uses `npm.cmd --prefix frontend run dev` alongside the default backend. Open the printed 127.0.0.1 URL. Run the production build again before using the Python-served UI.
- Linux/macOS are unverified. Use Python 3.14, .venv/bin/python, npm, a platform-matched official Stockfish binary and the same environment/Settings trust procedure. Default data falls back to ~/.local/share/Plytrace/Study-v1. The Windows engine integration suite expects the pinned Windows binary.

[Architecture](docs/ARCHITECTURE.md) · [Analysis methodology](docs/ANALYSIS_METHODOLOGY.md) · [Decisions](docs/DECISIONS.md) · [Test report and screenshots](TEST_REPORT.md) · [Progress](PROGRESS.md)

Plytrace is licensed under GPL-3.0-or-later. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
