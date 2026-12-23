# Decisions
- Use SQLite with ordered SQL migrations, short transactions and a single file-locked worker. Keep the original PGN, history and typed engine comparisons together by revision.
- Use the installed Python 3.14 and Node 24. Serve one local origin. Keep engine binaries and all personal data out of Git.
- Use metadata supplied with finished games for openings. Leave unknowns visible. Build the board and charts in SVG/CSS and React so the same board supports review and blinded exercises.
