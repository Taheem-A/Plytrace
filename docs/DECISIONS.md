# Decisions
- Use SQLite with ordered SQL migrations, short transactions and a single file-locked worker. Keep the original PGN, history and typed engine comparisons together by revision.
- Use the installed Python 3.14 and Node 24. Serve one local origin. Keep engine binaries and all personal data out of Git.
- Use metadata supplied with finished games for openings. Leave unknowns visible. Build the board and charts in SVG/CSS and React so the same board supports review and blinded exercises.
- Use the published Windows x64 universal SF19 archive and pin both the ZIP and the resulting executable. A trusted digest for other binaries can only be set outside the web UI.
- Python-chess 2.0 uses comments lists and named WDL counts. Its tolerant PGN parser is paired with a lexical and move-count check. Keep UTF-8 input intact, including CRLF and an optional BOM.
- Preserve distinct active reviews for analysis settings through a selected run per game. A focused comparison is separate from review metrics. Use a versioned expectation heuristic and require completed scored iterations under bounded criteria.
- Real Stockfish sometimes emits legal-looking moves after a terminal draw. Cut the PV at the automatic outcome before saving it or showing material explanations. Reject illegal moves before that boundary.
- Keep startup data in a dedicated Study-v1 directory to avoid sharing tables or caches with other applications. Avoid destructive reset actions. Restore or start fresh in a separate directory.
- The chart and board renderers are original React/SVG components. No third-party chart library was needed. Stockfish is the only evaluator. Verified line facts and a deliberately narrow checking knight fork rule avoid unsupported coaching claims.

## Review Studio refinement

- Keep the original service running and build to frontend/dist/studio. A newly launched service serves this directory. This keeps the previous browser bundle paired with the existing backend until normal shutdown.
- Preserve the database schema, numerical method v1.0, Stockfish provenance, raw PGNs, active jobs and attempts. Derive classifier 2.0 from compatible evidence, including for Insights and annotated exports. Opening names in the library still come from metadata. Only the Book test uses the pinned CC0 prefix index.
- Extend the existing Studio with isolated review controls and reuse the original square mapping and SVG pieces. Practice and Inbox retain their existing board. Existing controls covered navigation, guessing, notes, engine lines and separate deep checks. The new work adds the synchronized overview, horizontal bar, gap-aware graph, manual marks, motion, verified evidence and editable temporary branches.
- Keep the recorded position count distinct from the hypothetical cursor. Branch work uses one worker with a separate cache identity and bounded queue. Legal replay validates displayed facts. The board uses dashed previews, verified attack geometry, absolute pins, relative pins with an explicit legal reply, and defenses with a legal recapture. Examples never imply the opponent must cooperate.
- Default to the actual initial position. Omit optional celebrations and automated featured positions. Omit estimated Elo until a representative held-out study can establish calibration. No new paid dependency or remote game submission.

## Analysis Engine 2.0 · December 23, 2026

- Separate eligibility from dispatch. A missing executable cannot make an import disappear. Use migration-time history opt-in and preserve existing queued work. Keep personal PGNs manual by default.
- Preserve the numerical 1.0 compatibility reader and classifier 2.0. Add schema 2.0 and deterministic search-policy keys. Keep the [official 19 pin](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19) and inspect the native handshake. Benchmark evidence is local and configuration-specific.
- Keep one worker, one search at a time. Persist phase results and restart interrupted calls. Bound per-position evidence and outstanding interactive requests. Favor latency for interactive calls, with a periodic protected phase for old jobs.
- Reserve activation for a complete new game pass when earlier finished evidence exists. Give the user a historical review selector. Keep puzzles keyed by original decision history and goal. Preserve old attempt evidence.
- Treat direct tablebase verification and manual neural analysis as separate evidence. Require explicit hash authorization. Default to disabled. Omit automatic neural scheduling to control load, with manual Quality and Exhaustive rechecks for disagreements. No new runtime dependency or bundled asset. Optional resources keep their upstream licenses and remain outside Git.
