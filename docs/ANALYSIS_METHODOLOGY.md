# Analysis methodology · evidence 2.0, numerical contract 1.0 and classifier 2.0

## What a score means

An analysis estimates the quality of a decision in a completed game. It cannot measure a person's true winning chances, prove optimal play, infer Elo or reproduce another service's accuracy score. The game result is the imported result. A mating forecast can exist in a game actually won on time. Missing or unclassified moves carry no quality score.

At every decision reconstruct the complete move stack from the initial board. The primary root search is unrestricted, single-PV. Reuse it for the played move only if the first moves match. Otherwise run a separate single-PV search constrained to the played legal root move. Both searches use the same root, resource settings and declared node ceiling. UCI resets search state between requests. Actual time, nodes and depth can differ. Forced mates may stop almost immediately. Multi-threaded searches may vary across runs.

| Preset | Primary target per search | Refinement ceiling per search |
|---|---:|---:|
| Preview | 100,000 | 333,333 |
| Standard | 300,000 | 1,000,000 |
| Deep | 1,500,000 | 5,000,000 |
| Quality | 10,000,000 | 30,000,000 then at most 50,000,000 |
| Exhaustive | 30,000,000 | 50,000,000 then at most 100,000,000 |
| Custom | 10,000–100,000,000 | Explicit cap from the base to 100,000,000 |

Extra MultiPV searches show up to three legal candidates sharing one allocation. Preview, Standard and Deep cap this allocation at the smaller of refinement and 1M. For Quality and Exhaustive allocate 5M and 10M respectively, doubled after refinement. For Custom allocate the larger of base and 1M up to the cap, doubled after refinement within that cap. Defense checks use the same allocation. Use them for major errors, events and high-budget reviews. The primary comparison remains independent. Deep position checks and exercise verification do not replace full-game results. Repeated identical requests reuse checkpoints.

### Perspective and uncertainty

Convert signed cp, signed mate distance and native Stockfish WDL to the **mover's** point of view at the pre-move root. Store White cp and mate separately. The studio starts with the first unrestricted result, then uses the played result at each successive half-move. Bounded, unstable or absent comparisons leave gaps. Checks ending in a terminal board show the actual outcome. The inspector retains the root score in Search evidence. The sign stays in White POV after a flip.

Graph height uses asinh(clamp(cp, −1200, 1200) / 40) / asinh(30). The horizontal bar uses 50% + 49% times that same value. These are display transforms only. Native centipawns are divided by 100 for text. Positive and negative mates occupy the display limits with distinct M notation. Repeated M and clipping markers are thinned for readability. Pointer and keyboard selection use the nearest actual index. Each cubic Bézier interval has both controls at the horizontal midpoint with the respective endpoint heights, producing monotone segments without overshoot. Only adjacent available samples connect. A deep check or variation can have a separate score while the chart continues to show saved mainline values. An illustrative line uses the root evaluation, the selected candidate's score on step one, then only terminal outcomes. Later PV steps have no independent evaluation.

For native counts W, D and L, expectation = (W + D/2)/(W + D + L). A positive forced mate maps to 1 and negative to 0 for comparison only. A terminal position after the move overrides expectation with its exact chess result, including 0.5 for an automatic draw. Stop displayed variations at the first automatic outcome, even when Stockfish supplies king moves beyond insufficient material. Claimable draws are not automatically claimed. Repetition and half-move rules use the full history.

Refine both primary searches at a common increased ceiling for a bound, missing expectation, played improvement above 0.002, contradictory mate direction, a mate change, loss ≥0.20 or distance ≤0.003 from a current or original label boundary. Inspect individual UCI info messages to avoid carrying forward old bound flags. When the refined search ends in a bound, a previous fully scored iteration from that search can qualify only if its node count reaches the initial budget, its first move agrees with the final PV and bestmove, the mate score is identical, and expectations differ by at most 0.03. Record the interrupted bound separately. Otherwise keep the bound and mark the comparison unclassified. A stable first and refined search that change label by more than 0.08 in loss also produce an unclassified result. Numerical differences are rounded to six decimals for threshold comparisons.

### Search policy sf-2.0

Each escalation starts both root searches again, with reuse only on a match. For example a critical Quality decision can request 2 × (10 + 30 + 50) million nodes before panels. Single pass and rechecked describe usable evidence. Neither is a calibrated confidence rating or proof. The worker records the work once per UCI invocation and keeps the final scored report, relevant preceding iteration fields, comparisons, candidates, responses and reasons. Node counts can overshoot. A score without a bound flag is an engine estimate. Actual search work can exceed the work associated with an accepted completed iteration.

The adaptive profiles use the classifier bands 0.02, 0.05, 0.10 and 0.20, with ±0.003 tolerance on rounded loss. Other first-pass triggers include sign change, focused request, mate transition, large loss, missing WDL expectation, inconsistent pair, bound, final move mismatch, short delivery and instability. A preferred root move change, mate-direction change or expectation shift over 0.08 across the last two distinct scored depths triggers a recheck. Compare the last two valid search stages similarly, including absolute loss change over 0.08. Non-mating pairs below an 80% smaller-to-larger effective node ratio require review. Recheck a candidate gap within 0.03 of the exceptional-label gap of 0.18 or a contradicting panel leader with expectation differing by more than 0.08. A stable large loss of at least 0.20 or a mate transition still receives the final adaptive stage. Custom has one distinct optional follow-up. Legacy profiles retain their original additional raw-label boundaries and lower ceilings.

Stop when stable or at the last available target. Persistent reliability or stability failures yield Unclassified with no numerical loss. An explicit per-search time cap stops escalation if reached in a matched search. A stopped panel cannot substantiate an exceptional label. Unresolved decisions remain auditable and excluded from quality. A completed review means a result record for each recorded decision, including explicit Unclassified decisions. A user stop never fabricates a result. The chart and primary classification ignore secondary verification and direct tablebase probes.

### Supplemental evidence

Stockfish advertises SyzygyPath, SyzygyProbeLimit and Syzygy50MoveRule. On the pinned build the limit reaches seven pieces. Trusted sets enable the rule and cap probing at the lesser of engine and manifest maxima. A file count or maximum gives no guarantee of complete coverage. Engine hits are cumulative within a call and summed over distinct primary calls. They can occur below the root.

Direct confirmation is conservative. Require a nonterminal fresh zero-clock root without castling rights and direct WDL and DTZ probes for the root and each distinct compared successor, or an actual terminal successor. Invert the successor sign for the mover. Check rule history, claims, repetition, DTZ consistency and distance from the fifty-move boundary. A missing dependency or rule ambiguity keeps ordinary search evidence. Native table codes are +2 win, +1 cursed win, 0 draw, −1 blessed loss and −2 loss. The ±1 outcomes draw under correct fifty-move claims. DTZ measures distance to zeroing under table conventions and does not give mate distance. See [Syzygy semantics](https://python-chess.readthedocs.io/en/latest/syzygy.html).

Manual Lc0 verification uses independently pinned engine and network, the same legal root, fresh UCI games and restricted roots when supported. Provisional defaults are 5,000 visits and 30 seconds per call, adjustable to 100–200,000 visits and 1–300 seconds. Native mover WDL alone supports a numerical neural loss. Missing WDL, unsupported restrictions, bounds, budget shortfall or material reversal leave it unavailable. Different root choices, mate signals or a difference of at least ten percentage points in the two engines' respective loss estimates invite a manual check. Neither model determines the other's grade.

### Scoring

Estimated loss is max(0, best expectation − played expectation). Small negative noise up to 0.002 is clamped. Larger unresolved reversals remain unclassified. When both scores are cp also show max(0, best cp − played cp). Mate and cp are never subtracted from one another. WDL saturation can mask large cp changes.

| Label | Stable decision rule |
|---|---|
| Forced | One legal move |
| Best | Played primary engine choice |
| Excellent | Alternative with loss ≤0.02, including ties |
| Good | Above 0.02 through 0.05 |
| Inaccuracy | Above 0.05 through 0.10 |
| Mistake | Above 0.10 through 0.20 |
| Blunder | Above 0.20 |
| Unclassified | Missing, bounded, inconsistent or unstable comparison |

Move Quality = 100 × (1 − mean eligible loss). Each stable, non-forced scored move has equal weight across a selection. Stats expose eligible, observed and total counts. No eligible moves means no quality value. Each side has a separate summary. The trend uses one observation per dated game. Aggregates include stable partial results from the active review only and use the current computation version. Engine hash and node profile counts identify the contributing configurations. Reanalyze under the same preset for comparable trends.

### Context and compatibility

Plytrace uses local native WDL. It does not model human rating or reproduce another site's review. The [public overview of move classifications](https://support.chess.com/en/articles/8572705-how-are-moves-classified-what-is-a-blunder-or-brilliant-etc) informs terminology. As with [different engine settings](https://support.chess.com/en/articles/11845102-why-did-my-move-classification-change-in-game-review), labels can change when the underlying evidence changes.

Keep raw numerical v1.0 searches and legacy raw tags in SQLite. Derive the 2.0 display, stats and exercise eligibility at read or creation time. Require current score version, matching history and usable PVs. Hide incompatible rows. Reject mismatched first move, mixed ceilings, bounds, unavailable expectation and inconsistent loss. Flag old unrefined decisions near current boundaries or at 20% loss and above. Deep check requests a separate comparison and preserves the original aggregates. It can reuse a compatible targeted search. Missing context falls back to ordinary labels. There is no bulk migration, relabel by old name or automatic rerun. Deep checks and branches use matching prior engine and budget evidence only when available.

After Unclassified and Forced, the first applicable context wins. Retain base, reason, numerical evidence and tags. Loss thresholds refer to estimated score points. A change of 0.01 is one percentage point (pp).

1. Newly allowed forced mate overrides to Blunder even in saturated WDL. Losing a positive mating forecast remains an explicit event even with no measurable WDL loss.
2. Miss requires previous mover loss ≥0.20. Invert that mover's two scores. The new side goes from ≤0.60 to ≥0.80, has a current preferred expectation ≥0.80 and plays to ≤0.60 with loss ≥0.20.
3. Great requires at least three legal options, the same first move in played, primary and leading MultiPV, loss ≤0.02, three distinct exact candidates with equal ceilings ≥900k and depth ≥16, leading expectation ≥0.45 within 0.05 of the primary, and a gap ≥0.18 to both others. This is a search estimate over the top candidates.
4. Brilliant upgrades that result only with primary expectation ≥0.55 and a quiet knight, bishop, rook or queen offer. The searched reply takes it, leaving a material deficit relative to the root of at least three points. The next move cannot be a capture. The line must end in mate for the mover or net gain of at least one point. Require two or three legal replies and independent coverage of all of them, each unbounded at ≥900k and depth ≥14, opponent expectation ≤0.45. New high-budget searches collect this extra evidence for qualifying offers. Older analyses lacking it cannot earn Brilliant. More complex sacrifices may be missed.
5. Tricky requires loss above 0.02 through 0.05, expectation ≥0.35, depth ≥14 and ceiling ≥100k. A forward noncapture check must leave one legal reply matching the PV, with a nonchecking preferred move. This narrow heuristic says nothing about how likely a particular player is to go wrong.
6. Book requires a normal start, exact ordered prefix through at most 64 half-moves of a bundled Lichess line, and loss ≤0.05. A prefix names one matching example. No transposition inference. Mate discontinuities bypass Great, Brilliant, Tricky and Book.

### Overview measures

Use game-time ratings. Tier eligibility begins at five stable non-forced decisions. Apply Excellent ≥98, Good ≥95, Fair ≥90, otherwise Needs work to the same two-decimal quality measure. This includes losing moves. A long decisive game may have very high quality even with mate events due to saturated WDL. No Elo estimate is calibrated. Future estimates would require representative rated data, opponent, rating band, pool, length and coverage controls, held-out validation, error and uncertainty intervals.

Each side's phase denominator includes all its moves in that phase. Tactics and Strategy denominators include only detected examples among stable decisions. Tactics includes checks to escape, mate forecasts or events, verified checking forks, immediate fork geometry, pins, legal recapture defenses, queen attacks, the constrained checking resource and lines with a piece captured on reply without an immediate legal recapture. Strategy is limited to castling and quiet minor-piece development off the home rank without check or a detected tactical condition. These subsets overlap phases. Their coverage does not estimate the number of undetected opportunities. Turning points rank stable losses above 0.05 or mate events by loss plus one for a mate event, breaking ties in game order. The initial board is always the default.

## Evidence and practice

Coaching replays every PV. Show actual checks, captures, promotions and checkmates in its first six half-moves. Material accounting uses pawn 1, knight/bishop 3, rook 5, queen 9 and looks at the end of that specific line. A checking knight fork requires an attack on an enemy rook or queen, a verified continuation where that knight captures the same piece after the reply, and no immediate legal recapture. It does not imply the opponent was forced to choose that continuation. The detector deliberately avoids speculative positional or sacrifice claims.

Lost forced mate means the preferred line had positive mate and the played line lost it. Allowed forced mate means the preferred line avoided negative mate and the played line gained it. Legacy only-strong-move tags are superseded by the candidate checks above.

Practice selects eligible personal decisions with loss above 0.05 and mate discontinuities. Exclude non-mate cases with preferred expectation below 0.05. Store the exact pre-decision history. Prioritize due positions and mate events, then loss. Find a strong move and avoid mate accept alternatives within 0.02 that avoid a negative mating score. Find the forced mate accepts a verified positive mate. An unseen legal attempt uses a fresh constrained comparison with the original settings. Unavailable, unstable or contradictory checks do not affect scheduling. Success advances through 1, 3, 7, 14 and 30 days and stays capped. Failure or reveal resets to 10 minutes.

## Historical measures

- Default Insights selects personal rated rapid games. All ratings includes unknowns. The date range is inclusive. Use archived UTC end date when available, otherwise the PGN date. Manual UTCDate and UTCTime identify games and are not assumed to be the end time. Plot recorded rating at game, keep public stats separate, never interpolate unseen rating changes.
- Use provider time class where available. For simple manual controls estimate pool from base + 40 × increment in seconds, with bullet below 180, blitz below 600 and rapid otherwise. A 1/N daily control is marked daily. Other expressions stay unknown.
- Opening uses ECO, Opening and official ECOUrl metadata. These grouping keys are independent of the new Book check. Samples below ten are flagged. Repeated-position counts require matching history.
- Clock is remaining time after a move. Spent = previous remaining for the same side + increment − current. Skip the first observation, missing clocks, incompatible controls and invalid increases. No lag correction is inferred. The ≤30-second and >30-second buckets show losses above 0.05 per eligible observed non-daily move, without causal claims.
- Phase v1 uses combined non-pawn, non-king material ≤20 for endgame, otherwise the first 20 board plies for opening, then middlegame. This is a heuristic.

Implementation references include the [Stockfish guide](https://official-stockfish.github.io/docs/stockfish-wiki/Home.html), [MultiPV and resources](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html), [python-chess UCI](https://python-chess.readthedocs.io/en/latest/engine.html) and [PGN and clock handling](https://python-chess.readthedocs.io/en/stable/pgn.html).
