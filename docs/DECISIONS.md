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
