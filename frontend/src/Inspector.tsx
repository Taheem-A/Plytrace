import { Evidence } from "./EnginePanel";
import { useState } from "react";
import {
  BookOpen,
  Check,
  CheckCheck,
  CircleDot,
  Diamond,
  DiamondPlus,
  Flag,
  GitFork,
  HelpCircle,
  Lock,
  Minus,
  Star,
  Target,
  TriangleAlert,
} from "lucide-react";
import {
  api,
  clock,
  quality,
  tell,
  type Detail,
  type Engine,
  type Ply,
  type Score,
  type Side,
} from "./data";
import { value } from "./Trajectory";
const symbols = {
  Brilliant: DiamondPlus,
  Great: Star,
  Best: Diamond,
  Excellent: CheckCheck,
  Good: Check,
  Book: BookOpen,
  Tricky: GitFork,
  Inaccuracy: CircleDot,
  Mistake: Flag,
  Miss: Target,
  Blunder: TriangleAlert,
  Forced: Lock,
  Unclassified: HelpCircle,
  "Not analyzed": Minus,
};
export function Grade({
  label = "Not analyzed",
  compact = false,
}: {
  label?: string;
  compact?: boolean;
}) {
  const Icon = symbols[label as keyof typeof symbols] || HelpCircle;
  return (
    <span
      className={"grade g-" + label.split(" ")[0]}
      title={label}
      aria-label={label}
    >
      <Icon aria-hidden />
      {!compact && label}
    </span>
  );
}
export function impact(s?: Score) {
  return s && s.loss != null
    ? s.loss + (s.tags.some((t) => t.includes("mate")) ? 1 : 0)
    : 0;
}
const sides: Side[] = ["white", "black"];
export function tier(q: number | null, n: number) {
  return n < 5 || q == null
    ? "Insufficient evidence"
    : q >= 98
      ? "Excellent"
      : q >= 95
        ? "Good"
        : q >= 90
          ? "Fair"
          : "Needs work";
}
const pp = (loss: number) => Number((loss * 100).toFixed(4)) + " pp";
export function Overview({
  g,
  select,
}: {
  g: Detail;
  select: (ids: number[], name: string) => void;
}) {
  const [parts, breakdown] = useState(false);
  const all = g.plies.map((_, i) => i),
    top = all
      .filter((i) => impact(g.scores[i]) > 0.05)
      .sort((a, b) => impact(g.scores[b]) - impact(g.scores[a]))[0];
  const t = g.scores[top],
    p = g.plies[top];
  return (
    <div className="overview">
      <div className="between">
        <strong>
          Move Quality <small> / 100 · scored</small>
        </strong>
        <small>
          Plytrace v{g.stats.white.version}{" "}
          {g.active && g.status !== "completed" && "· partial"}
        </small>
      </div>
      <div className="players">
        {sides.map((c) => {
          const s = g.stats[c];
          return (
            <div key={c}>
              <div className="playerName" title={g[c]}>
                <i className={"color " + c} />
                {g[c]}
              </div>
              <div>
                <strong>{quality(s)}</strong>{" "}
                <small>
                  {s.n}/{s.total}
                </small>
              </div>
              <small>{tier(s.quality, s.n)}</small>
            </div>
          );
        })}
      </div>
      <small title="Forced moves, unstable scores and missing moves excluded. Tiers require five scores.">
        100 × (1 − mean loss) · Elo estimate uncalibrated
      </small>
      <div className="subtabs">
        <button aria-pressed={!parts} onClick={() => breakdown(false)}>
          Move types
        </button>
        <button aria-pressed={parts} onClick={() => breakdown(true)}>
          Breakdown
        </button>
      </div>
      {!parts ? (
        <div className="counts">
          <div>
            <small>Jump to move</small>
            <small>White</small>
            <small>Black</small>
          </div>
          {Object.keys(symbols).map((name) => (
            <div key={name}>
              <Grade label={name} />
              {sides.map((c) => {
                const ids = all.filter(
                  (i) =>
                    g.plies[i].side === c &&
                    (g.scores[i]?.label || "Not analyzed") === name,
                );
                return (
                  <button
                    key={c}
                    aria-label={c + " " + name + " " + ids.length}
                    disabled={!ids.length}
                    onClick={() => select(ids, c + " · " + name)}
                  >
                    {g.stats[c].covered || name === "Not analyzed"
                      ? ids.length
                      : "—"}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      ) : (
        <>
          <div className="parts">
            <div>
              <small>Quality</small>
              <small>White</small>
              <small>Black</small>
            </div>
            {["Opening", "Middlegame", "Endgame", "Tactics", "Strategy"].map(
              (name, k) => (
                <div key={name}>
                  <b>{name}</b>
                  {sides.map((c) => {
                    const ids = all.filter(
                      (i) =>
                        g.plies[i].side === c &&
                        (k < 3
                          ? g.plies[i].phase === name
                          : g.scores[i]?.subsets.includes(name)),
                    );
                    const scored = ids
                      .map((i) => g.scores[i])
                      .filter((s) => s?.loss != null && s.label !== "Forced");
                    const n = scored.length,
                      q = n
                        ? Math.round(
                            10000 *
                              (1 - scored.reduce((a, s) => a + s.loss!, 0) / n),
                          ) / 100
                        : null;
                    return (
                      <button
                        key={c}
                        disabled={!ids.length}
                        onClick={() => select(ids, c + " · " + name)}
                      >
                        {q?.toFixed(1) ?? "—"} · {n}/{ids.length}
                        <small>{tier(q, n)}</small>
                      </button>
                    );
                  })}
                </div>
              ),
            )}
          </div>
          <p>
            Five scored decisions required per tier. Tactics include verified
            threats and defenses. Strategy samples development and castling
            outside detected tactics. Both overlap phases. Only detected
            opportunities count.
          </p>
        </>
      )}
      {t ? (
        <button
          className="swing"
          onClick={() => select([top], "Turning point")}
        >
          <b>
            Turning point · {p.num}
            {p.san}
          </b>
          {p.side === "white" ? "White" : "Black"}{" "}
          {t.tags.includes("Allowed forced mate")
            ? "allowed forced mate"
            : t.tags.includes("Lost forced mate")
              ? "lost a forced mate"
              : "gave up " + pp(t.loss!) + " of expected score"}{" "}
          vs {t.best.san[0]}.
        </button>
      ) : (
        <p>No verified turning point yet.</p>
      )}
    </div>
  );
}
export function Decision({
  p,
  s,
  engine,
  show,
  guess,
}: {
  p: Ply;
  s?: Score;
  engine?: Engine;
  show: (l: "played" | "best") => void;
  guess?: () => void;
}) {
  const same = s && s.best.pv[0] === s.played.pv[0];
  const lines = s ? (same ? [s.played] : [s.played, s.best]) : [];
  return (
    <>
      <div className="between">
        <h2>
          {p.num} {p.san}
        </h2>
        <Grade label={s?.label} />
      </div>
      <small>
        {p.side} · {p.phase} {p.clock != null && " · " + clock(p.clock)}{" "}
        {p.spent != null && " · " + p.spent + "s spent"}{" "}
        {s &&
          " · v" +
            s.classifier +
            (s.base !== s.label ? " · base " + s.base : "")}
      </small>
      {s ? (
        <>
          <div className="compare">
            {lines.map((l, k) => (
              <div key={k}>
                <span>
                  {s.loss == null
                    ? k
                      ? "Candidate"
                      : "Played"
                    : same
                      ? "Played · preferred"
                      : k
                        ? "Preferred"
                        : "Played"}{" "}
                  <b>{l.san[0]}</b>
                </span>
                <strong>
                  {value(l, l.pv[0] === p.uci ? p : undefined)?.text ||
                    "Untrusted"}
                </strong>
              </div>
            ))}
            <small>
              {s.loss == null
                ? "Not comparable"
                : s.label === "Forced"
                  ? "Only legal move · excluded"
                  : "Mover loss · " +
                    pp(s.loss) +
                    (s.cpLoss != null ? " · " + s.cpLoss + " cp" : "")}{" "}
              · White POV
            </small>
          </div>
          {s.tags.map((t) => (
            <b className="event" key={t}>
              {t}
            </b>
          ))}
          {s.loss != null && (
            <>
              {s.context && <p>{s.context}</p>}
              {s.observation && <p>{s.observation}</p>}
              {s.tactic && <p>{s.tactic}</p>}
              {lines.map((l, k) => (
                <p key={k}>
                  <b>{k ? "Preferred" : "Played"} </b>
                  {l.san.slice(0, 5).join(" ")}
                  {l.facts[0] ? " · " + l.facts[0] : ""}
                </p>
              ))}
              {!same && (
                <small>
                  {s.loss
                    ? s.best.san[0] +
                      " retains " +
                      pp(s.loss) +
                      " more expected score."
                    : "Expected scores are tied within search tolerance."}{" "}
                  Lines illustrate possible play, without proving a plan.
                </small>
              )}
              {same &&
                !s.observation &&
                !s.tactic &&
                !s.context &&
                !s.played.facts.length && (
                  <small>
                    Search prefers this line. No specific motif verified.
                  </small>
                )}
            </>
          )}
          {s.needsCheck && (
            <p>Extra search recommended · borderline or unstable evidence.</p>
          )}
          <div className="actions">
            <button className="primary" onClick={() => show("played")}>
              Show why
            </button>
            {!same && (
              <button onClick={() => show("best")}>
                {s.loss == null ? "Candidate line" : "Better line"}
              </button>
            )}
            {guess && <button onClick={guess}>Guess move</button>}
          </div>
          <details>
            <summary>Search evidence · {s.confidence || "legacy"}</summary>
            <Evidence s={s} />
            <p>
              {engine?.name} · {engine?.sha?.slice(0, 12)} ·{" "}
              {s.refined ? "refined" : "initial"} · {s.legal} legal moves
            </p>
            {[...lines, ...s.alternatives, ...(s.defenses ?? [])].map(
              (l, k) => (
                <p key={k}>
                  {k >= lines.length + s.alternatives.length
                    ? "Defense after offer"
                    : k >= lines.length
                      ? "Candidate"
                      : k
                        ? "Preferred"
                        : "Played"}{" "}
                  · {l.san.slice(0, 6).join(" ")} · {value(l)?.text || "bound"}{" "}
                  · mover W/D/L {l.wdl?.join("/") || "—"} · depth {l.depth} ·{" "}
                  {(l.actualNodes ?? l.nodes)?.toLocaleString()} /{" "}
                  {l.limit.toLocaleString()} nodes · {l.stop} ·{" "}
                  {l.elapsed ?? l.seconds}s · {l.nps?.toLocaleString()} nodes/s{" "}
                  {l.interruptedBound && "· completed iteration"}
                </p>
              ),
            )}
          </details>
        </>
      ) : (
        <>
          <p>No comparison yet for this decision.</p>
          {guess && <button onClick={guess}>Guess move</button>}
        </>
      )}
      {p.terminal && <b>{p.terminal.replaceAll("_", " ")}</b>}
      {p.comment && (
        <details>
          <summary>PGN annotation</summary>
          <p>{p.comment}</p>
        </details>
      )}
    </>
  );
}
export function Notes({ g, refresh }: { g: Detail; refresh: () => void }) {
  const [reviewed, mark] = useState(!!g.reviewed),
    [notes, write] = useState(g.notes);
  async function save(done = reviewed) {
    await api("games/" + g.id, { reviewed: done, notes });
    mark(done);
    refresh();
    tell("Study saved");
  }
  return (
    <>
      <h2>Study notes</h2>
      <textarea
        aria-label="Study notes"
        maxLength={30000}
        value={notes}
        rows={7}
        onChange={(e) => write(e.target.value)}
      />
      <div className="actions">
        <button className="primary" onClick={() => save()}>
          Save notes
        </button>
        <button onClick={() => save(!reviewed)}>
          {reviewed ? "Reviewed · undo" : "Mark reviewed"}
        </button>
        <a href="#practice">Practice</a>
      </div>
      <div className="actions">
        <a href={"/api/games/" + g.id + "/pgn"} download>
          Raw PGN
        </a>
        <a href={"/api/games/" + g.id + "/pgn?annotated=true"} download>
          Annotated PGN
        </a>
        <button
          onClick={async () => {
            await navigator.clipboard.writeText(g.raw);
            tell("PGN copied");
          }}
        >
          Copy
        </button>
        {g.source && (
          <a href={g.source} target="_blank" rel="noreferrer">
            Source
          </a>
        )}
      </div>
      <p>
        {g.date} · {g.pool} · {g.reason} · {g.result} · {g.opening}
      </p>
      <details>
        <summary>Original PGN</summary>
        <p>{g.raw}</p>
      </details>
    </>
  );
}
