# Review Studio

Open a completed game from Library. The first position is always the actual starting board. A link from Insights or Practice takes you to the specified decision. On smaller screens, use Moves and Details to switch panels.

## Reading a game

- **Overview** compares White and Black using their recorded game ratings. The fraction beside Move Quality counts eligible decisions over all moves for that side. Forced, unclassified and unsearched moves remain visible. Click a count, a phase or a turning point to inspect the actual moves. Return to Moves to clear the filter.
- **Decision** compares the move with the engine's preferred choice under a common search ceiling. A single row means that the moves match. Loss belongs to the mover and is measured in percentage points of estimated score. A positive pawn score or mate favors White in either orientation. Open Search evidence for WDL, depth, nodes, elapsed search time and extra candidates. Deep check runs separately. Use game result restores the stored comparison.
- **Trajectory** always shows the recorded history. The ivory region favors White and the charcoal region favors Black. Small differences are expanded using a fixed compressed scale. The endpoints are ±12 pawns. Hover, tap, or focus the chart and use the arrow keys for exact samples, even beyond the cap. Gaps have no trusted score. M marks a mating evaluation. The last move on a checkmated board says who delivered mate. Resignation and timeout are recorded results.
- **Compare before move** returns the board and graph to the preceding sample while the inspector retains the selected decision. Teal shows the preferred first move and violet the played one. **Show why** starts a legal illustration at the pre-move root. Switch between Played line and Better line to compare possible replies. Dashed teal indicates a future move. Solid red indicates a relationship already present on that exact board. Solid teal shows a legal recapture defense. A visible attack or pin alone cannot establish a material win. Follow Back, Forward or the SAN strip, then Mainline to return.
- **Guess move** hides the graph, move list and analysis until reveal. Use Practice for graded exercises. **Notes** has the explicit save and review controls, PGN downloads, copy and source when available.

## Working on the board

Right-click toggles a square. Right-drag draws an arrow. For a knight offset, move first along the horizontal or vertical leg you want. An ambiguous first motion chooses horizontal. Draw the same arrow in either direction to erase it. Left-click clears manual drawings, as does beginning a move. Use the eraser to clear without moving. The pen button also supports keyboard or touch selection of two endpoints. Choose the same square twice for a highlight. Legal piece dragging still works in pen mode. Manual marks are temporary and reset on changing position or flipping. Clearing them preserves engine evidence.

Drag a piece or choose two squares to try a move. Pick a promotion piece when prompted. The recorded next move advances the mainline. An alternative opens a variation. Back and Forward navigate the variation. A different move after Back replaces the temporary suffix. Return to game restores the previous selection and before/after position. The graph stays on recorded history throughout. A position with a terminal chess outcome cannot be extended.

Each hypothetical move receives a lower-budget Preview, or a separate Deep check on request. Results are cached locally by game revision, anchored move history, engine and settings. Preview can differ from a previously saved analysis. Switch away at any time. A running search may finish and populate the cache. Lines are temporary, bounded to 64 half-moves and excluded from game exports, counts, statistics and training. There is no branch save or export action.

## Interpretation

Read the [score and label rules](ANALYSIS_METHODOLOGY.md) for the local thresholds, conditional labels, phase samples and limits. No rating estimate is calibrated. Quality can stay high through long winning or losing positions where WDL is saturated. Compare the mate events, actual continuation and centipawn evidence alongside it.
