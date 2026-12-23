# Analysis methodology · v1.0

## What a score means

An analysis estimates the quality of a decision in a completed game. It cannot measure a person's true winning chances, prove optimal play, infer Elo or reproduce another service's accuracy score. The game result is the imported result. A mating forecast can exist in a game actually won on time. Missing or unclassified moves carry no quality score.

At every decision reconstruct the complete move stack from the initial board. The primary root search is unrestricted, single-PV. Reuse it for the played move only if the first moves match. Otherwise run a separate single-PV search constrained to the played legal root move. Both searches use the same root, resource settings and declared node ceiling. UCI resets search state between requests. Actual time, nodes and depth can differ. Forced mates may stop almost immediately. Multi-threaded searches may vary across runs.

| Preset | Primary target per search | Refinement ceiling per search |
|---|---:|---:|
| Preview | 100,000 | 333,333 |
| Standard | 300,000 | 1,000,000 |
| Deep | 1,500,000 | 5,000,000 |
| Custom | 10,000–3,000,000 | min(5,000,000, round(10 × primary / 3)) |

Extra MultiPV searches show up to three legal candidates, capped at one million nodes. Use them for major errors, events and high-budget reviews. The primary comparison remains independent. Deep position checks and exercise verification do not replace full-game results. Repeated identical requests reuse checkpoints.

### Perspective and uncertainty

Convert signed cp, signed mate distance and native Stockfish WDL to the **mover's** point of view at the pre-move root. Store White cp and mate separately. The studio graph uses White's value of the played line, with ±6 pawns as the visual clipping range. M indicates mate. Gaps denote absent or bounded lines. The side bar shows the White share of model expectation for the preferred line before the decision, or the played line after. Flip changes orientation only.

For native counts W, D and L, expectation = (W + D/2)/(W + D + L). A positive forced mate maps to 1 and negative to 0 for comparison only. A terminal position after the move overrides expectation with its exact chess result, including 0.5 for an automatic draw. Stop displayed variations at the first automatic outcome, even when Stockfish supplies king moves beyond insufficient material. Claimable draws are not automatically claimed. Repetition and half-move rules use the full history.

Refine both primary searches at a common increased ceiling for a bound, missing expectation, played improvement above 0.002, contradictory mate direction, a mate change, loss ≥0.25 or distance ≤0.003 from a label boundary. Inspect individual UCI info messages to avoid carrying forward old bound flags. When the refined search ends in a bound, a previous fully scored iteration from that search can qualify only if its node count reaches the initial budget, its first move agrees with the final PV and bestmove, the mate score is identical, and expectations differ by at most 0.03. Record the interrupted bound separately. Otherwise keep the bound and mark the comparison unclassified. A stable first and refined search that change label by more than 0.08 in loss also produce an unclassified result. Numerical differences are rounded to six decimals for threshold comparisons.

### Scoring

Estimated loss is max(0, best expectation − played expectation). Small negative noise up to 0.002 is clamped. Larger unresolved reversals remain unclassified. When both scores are cp also show max(0, best cp − played cp). Mate and cp are never subtracted from one another. WDL saturation can mask large cp changes.

| Label | Stable decision rule |
|---|---|
| Forced | One legal move |
| Preferred | Played primary engine choice |
| Close | Alternative with loss ≤0.02 |
| Playable | Above 0.02 through 0.05 |
| Slip | Above 0.05 through 0.12 |
| Error | Above 0.12 through 0.25 |
| Critical | Above 0.25 |
| Unclassified | Missing, bounded, inconsistent or unstable comparison |

Move Quality = 100 × (1 − mean eligible loss). Each stable, non-forced scored move has equal weight across a selection. Stats expose eligible, observed and total counts. No eligible moves means no quality value. Each side has a separate summary. The trend uses one observation per dated game. Aggregates include stable partial results from the active review only and use the current computation version. Engine hash and node profile counts identify the contributing configurations. Reanalyze under the same preset for comparable trends.

## Evidence and practice

Coaching v1 replays every PV. Show actual checks, captures, promotions and checkmates in its first six half-moves. Material accounting uses pawn 1, knight/bishop 3, rook 5, queen 9 and looks at the end of that specific line. A checking knight fork requires an attack on an enemy rook or queen, a verified continuation where that knight captures the same piece after the reply, and no immediate legal recapture. It does not imply the opponent was forced to choose that continuation. The detector deliberately avoids speculative positional or sacrifice claims.

Lost forced mate means the preferred line had positive mate and the played line lost it. Allowed forced mate means the preferred line avoided negative mate and the played line gained it. An only-strong-move tag requires near-optimal play, top MultiPV agreement, all requested candidates with depth ≥16 at a budget ≥900k, no bounds and an expectation gap above 0.15. It remains an engine estimate.

Practice selects eligible personal slips or worse and mate discontinuities. Exclude non-mate cases with preferred expectation below 0.05. Store the exact pre-decision history. Prioritize due positions and mate events, then loss. Find a strong move and avoid mate accept alternatives within 0.02 that avoid a negative mating score. Find the forced mate accepts a verified positive mate. An unseen legal attempt uses a fresh constrained comparison with the original settings. Unavailable, unstable or contradictory checks do not affect scheduling. Success advances through 1, 3, 7, 14 and 30 days and stays capped. Failure or reveal resets to 10 minutes.

## Historical measures

- Default Insights selects personal rated rapid games. All ratings includes unknowns. The date range is inclusive. Use archived UTC end date when available, otherwise the PGN date. Manual UTCDate and UTCTime identify games and are not assumed to be the end time. Plot recorded rating at game, keep public stats separate, never interpolate unseen rating changes.
- Use provider time class where available. For simple manual controls estimate pool from base + 40 × increment in seconds, with bullet below 180, blitz below 600 and rapid otherwise. A 1/N daily control is marked daily. Other expressions stay unknown.
- Opening uses ECO, Opening and official ECOUrl metadata. No additional dataset or transposition matching. Samples below ten are flagged. Repeated-position counts require matching history.
- Clock is remaining time after a move. Spent = previous remaining for the same side + increment − current. Skip the first observation, missing clocks, incompatible controls and invalid increases. No lag correction is inferred. The ≤30-second and >30-second buckets show slips or worse per eligible observed non-daily move, without causal claims.
- Phase v1 uses combined non-pawn, non-king material ≤20 for endgame, otherwise the first 20 board plies for opening, then middlegame. This is a heuristic.

Implementation references include the [Stockfish guide](https://official-stockfish.github.io/docs/stockfish-wiki/Home.html), [MultiPV and resources](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html), [python-chess UCI](https://python-chess.readthedocs.io/en/latest/engine.html) and [PGN and clock handling](https://python-chess.readthedocs.io/en/stable/pgn.html).
