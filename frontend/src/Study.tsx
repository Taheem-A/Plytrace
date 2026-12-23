import { useState } from "react";
import { ArrowRight, Target, Eye, RotateCcw } from "lucide-react";
import {
  api,
  go,
  openGame,
  pct,
  quality,
  useData,
  when,
  type Context,
  type Dict,
  type Line,
  type Point,
  type Report,
  type Side,
} from "./data";
import { Board } from "./Board";
import { Filters, Picker } from "./Library";
type Exercise = {
  id: number;
  goal: string;
  stage: number;
  last: number | null;
  due: number;
  date: string;
  opponent: string;
};
type Answer = {
  accepted: boolean;
  revealed: boolean;
  unavailable?: string;
  checking?: number;
  solution: Line;
  played?: Line;
  due: number;
  game: number;
  ply: number;
};
export function Practice({ status, refresh }: Context) {
  const [round, change] = useState(0),
    [chosen, select] = useState(0);
  const queue = useData<Exercise[]>("practice", round);
  const item = queue?.find((x) => x.id === chosen) || queue?.[0];
  function next(id?: number) {
    select(id || queue?.find((x) => x.id !== item?.id)?.id || 0);
    change(round + 1);
    refresh();
  }
  return (
    <>
      <div className="title">
        <h1>Practice</h1>
        <span>
          {status.due} due · {status.exercises} saved
        </span>
      </div>
      {!queue ? (
        "Loading exercises…"
      ) : !item ? (
        <div className="card empty">
          <Target />
          <h2>No exercises yet</h2>
          <p>
            Analyze personal games to practice verified mistakes and mate
            opportunities.
          </p>
          <a href="#library" className="button primary">
            Open library
          </a>
        </div>
      ) : (
        <ExerciseView
          key={item.id + "-" + round}
          item={item}
          queue={queue}
          next={next}
          refresh={refresh}
        />
      )}
    </>
  );
}
function ExerciseView({
  item,
  queue,
  next,
  refresh,
}: {
  item: Exercise;
  queue: Exercise[];
  next: (id?: number) => void;
  refresh: () => void;
}) {
  const path = "practice/" + item.id;
  const data = useData<{ fen: string; side: Side; legal: string[] }>(path);
  const [move, choose] = useState(""),
    [feedback, show] = useState<Answer>(),
    [busy, wait] = useState(false);
  async function submit(reveal: boolean) {
    wait(true);
    try {
      let r = await api<Answer>(path, { move, reveal });
      if (r.checking) {
        const job = r.checking;
        for (let i = 0; i < 180; i++) {
          await new Promise((resolve) => setTimeout(resolve, 500));
          const { status } = await api<{ status: string }>("check/" + job);
          if (status === "completed") {
            r = await api<Answer>(path, { move });
            break;
          }
          if (!["running", "queued"].includes(status)) break;
        }
        if (r.checking)
          r.unavailable =
            "Verification unavailable. No score recorded. Try again later.";
      }
      show(r);
      refresh();
    } finally {
      wait(false);
    }
  }
  if (!data) return <p>Opening exercise…</p>;
  const done = !!feedback?.solution;
  return (
    <div className="studio">
      <section className="boardArea">
        <Board
          fen={data.fen}
          side={data.side}
          highlight={move}
          legal={data.legal}
          choose={done || busy ? undefined : choose}
          arrows={done ? [feedback!.solution.pv[0]] : []}
        />
      </section>
      <section className="inspect">
        <div className="card pad stack">
          <span className="eyebrow">{data.side} to move</span>
          <h2>{item.goal}</h2>
          {!done && (
            <small>
              {item.goal === "Find the forced mate"
                ? "Find a move with a verified mating score."
                : "Aim within 2 percentage points of the preferred line without allowing mate."}
            </small>
          )}
          {done && feedback ? (
            <>
              <h3 className={feedback.accepted ? "Preferred" : "event"}>
                {feedback.revealed
                  ? "Solution revealed"
                  : feedback.accepted
                    ? "Correct"
                    : "Try this line"}
              </h3>
              <div className="solution">
                {feedback.solution.san.slice(0, 9).join(" ")}
              </div>
              {feedback.played && (
                <p>Your line · {feedback.played.san.slice(0, 7).join(" ")}</p>
              )}
              <p>Next due {when(feedback.due)}</p>
              <div className="row">
                <button onClick={() => next(item.id)}>
                  <RotateCcw />
                  Retry
                </button>
                {queue.length > 1 && (
                  <button className="primary" onClick={() => next()}>
                    Next exercise <ArrowRight />
                  </button>
                )}
              </div>
              <button
                className="text"
                onClick={() => openGame(feedback.game, feedback.ply)}
              >
                Return to game <ArrowRight />
              </button>
            </>
          ) : (
            <>
              <p>Choose a piece, then a destination. Submit one move.</p>
              <div className="solution">
                {move ? move.slice(0, 2) + " → " + move.slice(2) : "Your move"}
              </div>
              <button
                disabled={!move || busy}
                className="primary"
                onClick={() => submit(false)}
              >
                {busy ? "Verifying…" : "Submit move"}
                <ArrowRight />
              </button>
              <button disabled={busy} onClick={() => submit(true)}>
                <Eye />
                Reveal solution
              </button>
              {feedback?.unavailable && (
                <p role="alert">{feedback.unavailable}</p>
              )}
            </>
          )}
          <small>
            From {item.opponent} · {item.date || "Undated"} · Stage {item.stage}
            /5
          </small>
        </div>
        <div className="card pad stack">
          <h3>Practice queue</h3>
          <div className="exercises">
            {queue.map((q) => (
              <button
                disabled={busy}
                key={q.id}
                className={q.id === item.id ? "active" : ""}
                onClick={() => next(q.id)}
              >
                {q.opponent}
                {q.last === 0 ? " · Retry" : ""}
                <span className="grow" />
                <small>
                  {q.due <= Date.now() / 1000 ? "Due now" : when(q.due)}
                </small>
              </button>
            ))}
          </div>
          <small>
            Success intervals · 1, 3, 7, 14, 30 days. Mistakes and reveals reset
            to 10 minutes.
          </small>
        </div>
      </section>
    </div>
  );
}
type Metric = "rating" | "quality" | "loss" | "critical" | "mates";
function Trend({ points }: { points: Point[] }) {
  const [metric, select] = useState<Metric>("rating");
  const list = points.filter((p) => p.date);
  const value = (p: Point) => (metric !== "rating" && !p.n ? null : p[metric]);
  const nums = list.map(value).filter((n): n is number => n != null);
  const lo = metric === "rating" ? Math.min(...nums) - 5 : 0,
    hi = metric === "quality" ? 100 : Math.max(lo + 1, ...nums);
  const y = (n: number) => 148 - (136 * (n - lo)) / (hi - lo);
  const x = (i: number) =>
    list.length === 1 ? 300 : 10 + (580 * i) / (list.length - 1);
  const format = (n: number) => (metric === "loss" ? pct(n) : n);
  return (
    <section className="card pad stack">
      <div className="row">
        <h3>
          {
            {
              rating: "Rating at game",
              quality: "Move Quality per game",
              loss: "Mean loss per game",
              critical: "Critical moves",
              mates: "Mate events",
            }[metric]
          }
        </h3>
        <span className="grow" />
        <Picker
          label="Trend"
          value={metric}
          change={(m) => select(m as Metric)}
          options={["rating", "quality", "loss", "critical", "mates"]}
        />
      </div>
      {!nums.length ? (
        <p>No dated samples for this metric.</p>
      ) : (
        <>
          <div className="chart">
            <div>
              <small>{format(hi)}</small>
              <small>{format(lo)}</small>
            </div>
            <svg
              viewBox="0 0 600 160"
              preserveAspectRatio="none"
              role="img"
              aria-label={metric + " over games"}
            >
              {[12, 80, 148].map((h) => (
                <line
                  key={h}
                  x1="0"
                  x2="600"
                  y1={h}
                  y2={h}
                  stroke="var(--border)"
                  strokeDasharray="4 4"
                />
              ))}
              {list.map((p, i) => {
                const v = value(p),
                  prev = i ? value(list[i - 1]) : null;
                return (
                  v != null && (
                    <g key={p.game} onClick={() => openGame(p.game)}>
                      <title>
                        {p.date} · {p.opponent} · {format(v)}
                      </title>
                      {prev != null && (
                        <line
                          x1={x(i - 1)}
                          x2={x(i)}
                          y1={y(prev)}
                          y2={y(v)}
                          stroke="var(--accent)"
                          strokeWidth="2.4"
                        />
                      )}
                      <circle cx={x(i)} cy={y(v)} r="4" fill="var(--accent)" />
                    </g>
                  )
                );
              })}
            </svg>
          </div>
          <div className="row">
            <small>{list[0].date}</small>
            <span className="grow" />
            <small>{nums.length} games in order</small>
            <span className="grow" />
            <small>{list.at(-1)?.date}</small>
          </div>
        </>
      )}
    </section>
  );
}
const record = (o: Dict) => [o.Win || 0, o.Draw || 0, o.Loss || 0].join(" / ");
export function Analytics({ status, tick }: Context) {
  const [filters, set] = useState<Dict<string>>({ pool: "rapid", rated: "1" });
  const r = useData<Report>(
    "analytics?" + new URLSearchParams(filters),
    Math.floor(tick / 5),
  );
  return (
    <>
      <div className="title">
        <h1>Insights</h1>
        <a className="link" href="#practice">
          {status.due} due across all pools <ArrowRight />
        </a>
      </div>
      <Filters filters={filters} set={set} />
      {!r ? (
        "Calculating…"
      ) : !r.timeline.length ? (
        <div className="card empty">
          <h2>No matching personal games</h2>
          <p>
            Clear the rated filter for manually imported games with unknown
            rating status.
          </p>
        </div>
      ) : (
        <>
          <div className="metrics card">
            {[
              ["Games", r.timeline.length, r.unreviewed + " unreviewed"],
              [
                "Win / Draw / Loss",
                record(r.outcomes),
                "Opponent avg. " + (r.rival ?? "—") + " · n=" + r.rivals,
              ],
              [
                "Move Quality",
                quality(r.stats),
                r.stats.n + " / " + r.stats.total + " moves scored",
              ],
              ["Mean loss", pct(r.stats.loss), r.unscored + " unscored games"],
            ].map(([name, n, caption]) => (
              <div key={name}>
                <small>{name}</small>
                <h2>{n}</h2>
                <small>{caption}</small>
              </div>
            ))}
          </div>
          <div className="two">
            <Trend points={r.timeline} />
            <section className="card pad stack">
              <h3>Decision mix · v{r.stats.version}</h3>
              {Object.entries(r.stats.labels).map(([k, n]) => (
                <div key={k} className={"row tag " + k}>
                  <b>{k}</b>
                  <span className="grow" />
                  {n}{" "}
                  {["Forced", "Unclassified"].includes(k)
                    ? "excluded"
                    : " · " + pct(n / r.stats.n)}
                </div>
              ))}
              <small>
                {r.stats.covered} analyzed · {r.stats.cp?.toFixed(1) ?? "—"}{" "}
                mean cp loss ({r.stats.cpCount})
              </small>
              {Object.entries(r.profiles).map(([key, n]) => (
                <small key={key}>
                  {key} · {n} games
                </small>
              ))}
              <small>
                Move-weighted across active reviews, including partial scores.
                Current public rating · {r.current ?? "—"}
              </small>
            </section>
          </div>
          <h2>Opening repertoire</h2>
          <div className="card scroll">
            <table>
              <thead>
                <tr>
                  <th>Opening</th>
                  <th>Games</th>
                  <th>Win / Draw / Loss</th>
                  <th>Quality</th>
                  <th>Scored</th>
                </tr>
              </thead>
              <tbody>
                {r.openings.map((o) => (
                  <tr key={o.name}>
                    <td className="wrap">
                      <button
                        className="text"
                        onClick={() =>
                          go(
                            "library?" +
                              new URLSearchParams({
                                ...filters,
                                opening: o.name,
                              }),
                          )
                        }
                      >
                        {o.name}
                      </button>
                    </td>
                    <td>
                      {o.n}
                      {o.n < 10 && <small>Small sample</small>}
                    </td>
                    <td>{record(o.outcomes)}</td>
                    <td>{quality(o.stats)}</td>
                    <td>
                      {o.stats.n}/{o.stats.total}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="two">
            <section className="card pad stack">
              <h3>Key decisions</h3>
              {!r.examples.length && (
                <p>No scored mistakes in this selection.</p>
              )}
              {r.examples.slice(0, 8).map((x) => (
                <button
                  key={x.game + "-" + x.ply}
                  className="text"
                  onClick={() => openGame(x.game, x.ply)}
                >
                  {x.move} · {x.opponent}
                  <span className="grow" />
                  <span className={"tag " + x.label}>
                    {x.tags[0] || x.label} · {pct(x.loss)}
                  </span>
                </button>
              ))}
              {r.patterns.map((p) => (
                <details key={p.name}>
                  <summary>
                    {p.name} · {p.n}
                  </summary>
                  {p.examples.map((x) => (
                    <button
                      key={x.game + "-" + x.ply}
                      onClick={() => openGame(x.game, x.ply)}
                    >
                      {x.move} · {x.opponent}
                    </button>
                  ))}
                </details>
              ))}
            </section>
            <section className="card pad stack">
              <h3>Phase · mean loss</h3>
              {Object.entries(r.phase).map(([k, [n, v]]) => (
                <div key={k}>
                  {k} · {pct(v)} ({n} moves)
                </div>
              ))}
              <small>Heuristic based on ply and remaining material.</small>
              <h3>Time pressure</h3>
              {Object.entries(r.pressure).map(([k, [n, b]]) => (
                <div key={k}>
                  {k} · {b}/{n} slips or worse ({pct(b / n)})
                </div>
              ))}
              <small>
                {Object.keys(r.pressure).length
                  ? "Clock after each move. Association only."
                  : "No scored clock samples."}
              </small>
            </section>
          </div>
        </>
      )}
    </>
  );
}
