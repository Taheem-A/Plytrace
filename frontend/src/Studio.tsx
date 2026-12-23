import { useEffect, useRef, useState } from "react";
import { Chess } from "chess.js";
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  FlipVertical2,
  SkipBack,
  SkipForward,
  ArrowLeft,
  ArrowRight,
  Check,
  Download,
  ExternalLink,
  Copy,
  Eye,
} from "lucide-react";
import {
  api,
  clock,
  go,
  opposite,
  pct,
  presets,
  quality,
  score,
  tell,
  useData,
  type Context,
  type Detail,
  type Library,
  type Line,
  type Score,
  type Side,
  type Stats,
} from "./data";
import { Board } from "./Board";
import { Empty, Meta, Outcome, Picker } from "./Library";
export function Studio(ctx: Context & { id: number; start?: number }) {
  const list = useData<Library>(ctx.id ? "" : "games", ctx.id ? 0 : ctx.tick);
  const id = ctx.id || list?.games[0]?.id;
  const job = ctx.status.queue.find(
    (j) => j.game === id && j.kind === "review",
  );
  const g = useData<Detail>(
    id ? "games/" + id : "",
    (job?.id || 0) * 20000 +
      (job?.done || 0) * 10 +
      [
        "queued",
        "running",
        "completed",
        "failed",
        "paused",
        "canceled",
        "partial",
      ].indexOf(job?.status || ""),
  );
  return g ? (
    <Review key={g.id} {...ctx} g={g} />
  ) : list && !list.total ? (
    <Empty />
  ) : (
    <p>
      Opening game… <a href="#library">Back to library</a>
    </p>
  );
}
export function impact(s?: Score) {
  return s && s.loss != null
    ? s.loss + (s.tags.some((t) => t.includes("mate")) ? 1 : 0)
    : 0;
}
function Review({
  g,
  start,
  status,
  refresh,
  tick,
}: Context & { g: Detail; start?: number }) {
  const ps = g.plies,
    last = ps.length - 1;
  const [i, index] = useState(Math.min(last, Math.max(0, start || 0))),
    [before, pre] = useState(start !== undefined),
    [side, flip] = useState<Side>(g.side || "white");
  const [mine, filter] = useState(false),
    [guided, guide] = useState(false),
    [blind, hide] = useState(false),
    [guess, pick] = useState(""),
    [arrows, draw] = useState(true);
  const [preset, choose] = useState(status.settings.preset),
    [focus, focusOn] = useState<{ id: number; i: number }>(),
    [tab, setTab] = useState("Moves");
  const [branch, preview] = useState<{
    fens: string[];
    san: string[];
    idx: number;
    pv: string[];
  }>();
  const [reviewed, mark] = useState(!!g.reviewed),
    [notes, write] = useState(g.notes);
  const deep = useData<{ status: string; score?: Score }>(
    focus?.i === i ? "focus/" + focus.id : "",
    focus && status.queue.find((j) => j.id === focus.id)?.status !== "completed"
      ? tick
      : -1,
  );
  const p = ps[i],
    s = deep?.score || g.scores[i],
    atStart = before && i === 0;
  const turns = ps
    .map((p, k) => ({ p, k, s: g.scores[k] }))
    .filter((x) => !mine || !g.side || x.p.side === g.side);
  const key = turns
    .filter((x) => impact(x.s) > 0.05)
    .sort((a, b) => impact(b.s) - impact(a.s));
  const errors = ps.flatMap((p, k) =>
    p.side === g.side && impact(g.scores[k]) > 0.12 ? [k] : [],
  );
  const prev = errors.filter((k) => k < i).at(-1),
    next = errors.find((k) => k > i);
  function jump(k: number, b = false) {
    index(Math.min(last, Math.max(0, k)));
    pre(b || k < 0);
    preview(undefined);
    hide(false);
    pick("");
  }
  function step(n: number) {
    if (branch) {
      const idx = branch.idx + n;
      if (idx < 0) preview(undefined);
      else if (idx < branch.fens.length) preview({ ...branch, idx });
      return;
    }
    if (n > 0 && before) jump(i);
    else jump(i + n);
  }
  useEffect(() => {
    function keydown(e: KeyboardEvent) {
      if ((e.target as HTMLElement).matches("input,textarea,select") || blind)
        return;
      if (e.key === "ArrowRight") step(1);
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "Home") jump(-1);
      else if (e.key === "End") jump(last);
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  });
  const active = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const el = active.current;
    if (el?.parentElement)
      el.parentElement.scrollTop =
        el.offsetTop - el.parentElement.clientHeight / 2;
  }, [i, tab, guided, mine]);
  const fen = branch ? branch.fens[branch.idx] : before ? p.pre : p.post;
  const legal = blind
    ? new Chess(p.pre).moves({ verbose: true }).map((m) => m.lan)
    : undefined;
  const line = before ? s?.best : s?.played;
  const clockAt = (c: Side) =>
    clock(
      ps
        .slice(0, i + (before ? 0 : 1))
        .filter((x) => x.side === c)
        .at(-1)?.clock ?? null,
    );
  const player = (c: Side) => (
    <div className="player">
      <i className={"color " + c} />
      <b>{g[c]}</b>
      <span>{c === "white" ? g.wr : g.br}</span>
      {g.side === c && <small>You</small>}
      <span className="grow" />
      {clockAt(c) !== "—" && <b className="clock">{clockAt(c)}</b>}
    </div>
  );
  async function show(l: Line) {
    const data = await api<{ san: string[]; fens: string[] }>(
      "games/" + g.id + "/line",
      { ply: i, moves: l.pv },
    );
    preview({ ...data, idx: 0, pv: l.pv });
    pre(true);
  }
  async function save(done = reviewed) {
    await api("games/" + g.id, { reviewed: done, notes });
    mark(done);
    refresh();
    tell("Study saved");
  }
  const meter =
    line?.e != null && !line.bound
      ? p.side === "white"
        ? line.e
        : 1 - line.e
      : null;
  return (
    <>
      <div className="title compact">
        <div>
          <h1>
            <a href="#library" aria-label="Back to library">
              <ArrowLeft />
            </a>{" "}
            {g.side ? "vs. " : ""}
            {g.opponent} <Outcome g={g} />
          </h1>
          <Meta g={g} /> · {g.result}
        </div>
        <div className="row">
          <Picker
            label="Analysis profile"
            options={presets}
            value={preset}
            change={choose}
          />
          <button
            className="primary"
            disabled={!!status.engine.error}
            onClick={async () => {
              await api("queue", { ids: [g.id], preset });
              refresh();
              tell("Requested " + preset + " analysis");
            }}
          >
            {g.active ? "Analyze again" : "Analyze game"}
          </button>
        </div>
      </div>
      {status.engine.error && <p className="warn">{status.engine.error}</p>}
      <div className="studio">
        <section className="boardArea">
          {player(opposite(side))}
          <div className="boardwrap">
            {!blind && !branch && (
              <div
                className={"meter " + side}
                title="Model expectation · White share"
              >
                <div
                  style={{ height: meter == null ? "0" : meter * 100 + "%" }}
                />
                {meter == null && <small>?</small>}
              </div>
            )}
            <Board
              key={i + "-" + blind}
              fen={fen}
              side={side}
              highlight={
                branch
                  ? branch.pv[branch.idx]
                  : blind
                    ? guess
                    : before
                      ? ""
                      : p.uci
              }
              arrows={
                before && arrows && s && !blind && !branch
                  ? [...new Set([s.best.pv[0], p.uci])]
                  : []
              }
              legal={legal}
              choose={blind ? pick : undefined}
            />
          </div>
          {player(side)}
          {branch ? (
            <div className="row branch">
              <button onClick={() => preview(undefined)}>Mainline</button>
              <span>
                {branch.san.map((m, k) => (
                  <button
                    className={k === branch.idx ? "active" : ""}
                    key={k}
                    onClick={() => preview({ ...branch, idx: k })}
                  >
                    {m}
                  </button>
                ))}
              </span>
            </div>
          ) : (
            <div className="row position">
              <b>
                {before ? "Before" : "After"} {p.num}
                {blind ? "" : p.san}
              </b>
              <span className="grow" />
              {!blind && meter != null && (
                <small title="White expected score from engine WDL">
                  White {pct(meter)}
                </small>
              )}
              {!blind && (
                <button className="text" onClick={() => pre(!before)}>
                  {before ? "Show played move" : "Compare before move"}{" "}
                  <ArrowRight />
                </button>
              )}
            </div>
          )}
          {!blind && (
            <div className="travel card">
              {[
                [
                  "Flip board",
                  FlipVertical2,
                  () => flip(opposite(side)),
                  false,
                ],
                [
                  "Previous error",
                  ChevronsLeft,
                  () => jump(prev!, true),
                  prev == null,
                ],
                ["Start", SkipBack, () => jump(-1), atStart && !branch],
                ["Previous", ChevronLeft, () => step(-1), atStart && !branch],
                [
                  "Next",
                  ChevronRight,
                  () => step(1),
                  branch
                    ? branch.idx === branch.fens.length - 1
                    : i === last && !before,
                ],
                ["End", SkipForward, () => jump(last), i === last && !before],
                [
                  "Next error",
                  ChevronsRight,
                  () => jump(next!, true),
                  next == null,
                ],
              ].map(([title, Icon, click, disabled]) => {
                const Glyph = Icon as typeof ChevronRight;
                return (
                  <button
                    key={String(title)}
                    aria-label={String(title)}
                    title={String(title)}
                    onClick={click as () => void}
                    disabled={!!disabled}
                  >
                    <Glyph />
                  </button>
                );
              })}
            </div>
          )}
          {!blind && <Timeline g={g} i={i} jump={jump} />}
        </section>
        <section className="inspect">
          <div className="card">
            <div className="pad summary">
              <div className="row">
                <b>{g.opening}</b>
                <span className="grow" />
                <small>
                  {g.status || "Unanalyzed"} · {g.done || 0}/{g.total}
                </small>
              </div>
              {g.error && <p className="warn">{g.error}</p>}
              {g.config && (
                <small>
                  {g.config.engine?.name} · {g.config.nodes.toLocaleString()}{" "}
                  nodes/search · v{g.config.version}
                </small>
              )}
            </div>
            {blind ? (
              <div className="pad stack">
                <h2>What would you play?</h2>
                <p>Choose a {p.side} move on the board.</p>
                <button className="primary" onClick={() => hide(false)}>
                  <Eye />
                  Reveal comparison {guess && "· " + guess}
                </button>
              </div>
            ) : (
              <>
                <div className="tabs">
                  {["Moves", "Decisions", "Notes"].map((t) => (
                    <button
                      key={t}
                      className={tab === t ? "active" : ""}
                      onClick={() => {
                        setTab(t);
                        guide(t === "Decisions");
                        if (t === "Decisions" && g.side) filter(true);
                      }}
                    >
                      {t}
                    </button>
                  ))}
                </div>
                {tab === "Notes" ? (
                  <div className="pad stack">
                    <textarea
                      rows={5}
                      aria-label="Study notes"
                      value={notes}
                      onChange={(e) => write(e.target.value)}
                      placeholder="What did you notice?"
                    />
                    <button onClick={() => save()}>Save notes</button>
                  </div>
                ) : (
                  <>
                    <div className="row subbar">
                      {g.side && (
                        <label>
                          <input
                            type="checkbox"
                            checked={mine}
                            onChange={(e) => filter(e.target.checked)}
                          />{" "}
                          My moves only
                        </label>
                      )}
                      <span className="grow" />
                      {guided ? "Highest impact first" : "Mainline"}
                    </div>
                    <div
                      className={"moves " + (guided || mine ? "single" : "")}
                    >
                      {(guided ? key : turns).map(({ k, p, s }) => (
                        <button
                          ref={k === i ? active : null}
                          key={k}
                          className={k === i ? "current" : ""}
                          onClick={() => jump(k, guided)}
                        >
                          <small>{p.num}</small>
                          <b>{p.san}</b>
                          <span className={"tag " + s?.label}>{s?.label}</span>
                          {p.clock != null && <small>{clock(p.clock)}</small>}
                        </button>
                      ))}
                      {guided && !key.length && (
                        <p>No scored mistakes here yet.</p>
                      )}
                    </div>
                  </>
                )}
              </>
            )}
          </div>
          {!blind && (
            <div className="card pad stack">
              <div className="row">
                <h2>
                  {p.num} {p.san}
                </h2>
                <b className={"tag " + s?.label}>{s?.label}</b>
                <span className="grow" />
                <button
                  onClick={() => {
                    jump(i, true);
                    hide(true);
                    window.scrollTo(0, 0);
                  }}
                >
                  Guess move
                </button>
              </div>
              {guess && <div>Your choice · {guess}</div>}
              {s ? (
                <>
                  {deep?.score && (
                    <div className="row">
                      <small>Deep check · separate from game scores</small>
                      <button
                        className="text"
                        onClick={() => focusOn(undefined)}
                      >
                        Use game result
                      </button>
                    </div>
                  )}
                  <Inspector s={s} side={p.side} show={show} />
                </>
              ) : (
                <p>
                  {g.active
                    ? "No score yet for this decision."
                    : "Analyze this game to compare both lines and discover practice positions."}
                </p>
              )}
              {p.terminal && (
                <b>After the move · {p.terminal.replaceAll("_", " ")}</b>
              )}
              {i === last && <p>{g.reason || "Recorded result " + g.result}</p>}
              {s && (
                <details>
                  <summary>Search evidence</summary>
                  {[s.best, s.played].map((l, k) => (
                    <p key={k}>
                      {k ? "Played" : "Preferred"} · W/D/L{" "}
                      {l.wdl?.join(" / ") || "—"} · {l.bound ? "bound · " : ""}
                      {l.limit.toLocaleString()} node target · {l.seconds}s ·{" "}
                      {l.nps?.toLocaleString() || "—"} nodes/s
                    </p>
                  ))}
                </details>
              )}
              {p.comment && (
                <details className="wrap">
                  <summary>PGN annotation</summary>
                  <p>{p.comment}</p>
                </details>
              )}
              {p.spent != null && <small>Time spent · {p.spent}s</small>}
              <div className="row">
                {s && (
                  <label>
                    <input
                      type="checkbox"
                      checked={arrows}
                      onChange={(e) => draw(e.target.checked)}
                    />{" "}
                    Arrows
                  </label>
                )}
                <span className="grow" />
                <button
                  disabled={!!status.engine.error}
                  onClick={async () => {
                    const [id] = await api<number[]>("queue", {
                      ids: [g.id],
                      preset: "Deep",
                      ply: i,
                    });
                    focusOn({ i, id });
                    refresh();
                  }}
                >
                  Deep check{deep ? " · " + deep.status : ""}
                </button>
              </div>
            </div>
          )}
          {!blind && (
            <div className="card pad stack">
              <h3>Move Quality {g.status !== "completed" && "· partial"}</h3>
              {([side, opposite(side)] as Side[]).map((c) => (
                <StatsBlock key={c} name={g[c]} s={g.stats[c]} />
              ))}
              <div className="row">
                <button className="primary" onClick={() => save(!reviewed)}>
                  <Check />
                  {reviewed ? "Reviewed · undo" : "Mark reviewed"}
                </button>
                <button onClick={() => go("practice")}>Practice</button>
              </div>
              <div className="row">
                <a href={"/api/games/" + g.id + "/pgn"} download>
                  <Download />
                  Raw PGN
                </a>
                <a href={"/api/games/" + g.id + "/pgn?annotated=true"} download>
                  Annotated PGN
                </a>
                <button
                  className="text"
                  onClick={async () => {
                    await navigator.clipboard.writeText(g.raw);
                    tell("PGN copied");
                  }}
                >
                  <Copy />
                  Copy
                </button>
                {g.source && (
                  <a href={g.source} target="_blank" rel="noreferrer">
                    <ExternalLink />
                    Source
                  </a>
                )}
              </div>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
function Inspector({
  s,
  side,
  show,
}: {
  s: Score;
  side: Side;
  show: (l: Line) => void;
}) {
  return (
    <>
      {s.tags.map((t) => (
        <b key={t} className="event">
          {t}
        </b>
      ))}
      <div className="row">
        <small>Scores for {side}</small>
        <span className="grow" />
        <b>{s.loss == null ? "Uncertain" : pct(s.loss) + " loss"}</b>
        {s.cpLoss != null && <small>{s.cpLoss} cp</small>}
      </div>
      {s.loss == null && (
        <p>Bound or unstable after refinement. Excluded from quality.</p>
      )}
      {[
        s.best,
        s.played,
        ...s.alternatives.filter(
          (a) => ![s.best.pv[0], s.played.pv[0]].includes(a.pv[0]),
        ),
      ].map((l, k) => (
        <button key={k} className="line" onClick={() => show(l)}>
          <span>
            <i className={"dot " + (k === 1 ? "copper" : "")} />
            {["Preferred", "Played"][k] || "Candidate"} <b>{l.san[0]}</b>
            <strong>{score(l)}</strong>
          </span>
          <small>
            {l.san.slice(0, 9).join(" ")}
            {l.san.length > 9 ? " …" : ""}
          </small>
          <small>
            Depth {l.depth} · {l.nodes.toLocaleString()} nodes · {pct(l.e)}{" "}
            expected {l.interruptedBound && " · last complete iteration"}
          </small>
        </button>
      ))}
      {(s.best.facts.length > 0 || s.played.facts.length > 0) && (
        <div className="facts">
          {[s.best, s.played].map(
            (l, k) =>
              l.facts.length > 0 && (
                <p key={k}>
                  <b>{k ? "Played" : "Preferred"} line</b> ·{" "}
                  {l.facts.join(". ")}.
                </p>
              ),
          )}
        </div>
      )}
      <small>
        {s.refined ? "Refined comparison. " : ""}Select a line to replay it.
        Candidate searches are separate.
      </small>
    </>
  );
}
export function StatsBlock({ name, s }: { name: string; s: Stats }) {
  return (
    <div>
      <div className="row">
        <b>{name}</b>
        <span className="grow" />
        <strong>{quality(s)}</strong>
      </div>
      <small>
        {s.n} scored / {s.total} moves · {pct(s.loss)} mean loss ·{" "}
        {s.cp?.toFixed(1) ?? "—"} mean cp ({s.cpCount})
      </small>
      <div className="row">
        {Object.entries(s.labels).map(([k, n]) => (
          <small key={k} className={"tag " + k}>
            {k} {n}
          </small>
        ))}
      </div>
    </div>
  );
}
function Timeline({
  g,
  i,
  jump,
}: {
  g: Detail;
  i: number;
  jump: (n: number) => void;
}) {
  const l = g.scores[i]?.played;
  return (
    <section className="timeline card">
      <div className="row">
        <b>White evaluation · played line</b>
        <span className="grow" />
        {l ? score(l, true) : "—"}
      </div>
      <div className="plot">
        {g.plies.map((p, k) => {
          const l = g.scores[k]?.played,
            c = l?.whiteCP;
          return (
            <button
              aria-label={"Ply " + (k + 1)}
              key={k}
              onClick={() => jump(k)}
              title={p.num + p.san + " " + (l ? score(l, true) : "Unscored")}
              className={k === i ? "cursor" : ""}
            >
              {l &&
                !l.bound &&
                (c != null ? (
                  <i
                    style={{
                      height: Math.min(49, Math.abs(c) / 12) + "%",
                      bottom: c > 0 ? "50%" : undefined,
                      top: c <= 0 ? "50%" : undefined,
                      background: c > 0 ? "var(--accent)" : "var(--copper)",
                    }}
                  />
                ) : (
                  <small style={{ top: (l.whiteMate || 0) > 0 ? 0 : "60%" }}>
                    M
                  </small>
                ))}
            </button>
          );
        })}
      </div>
      <div className="row">
        <small>1 · ±6 pawns</small>
        <span className="grow" />
        <small>{g.total} plies</small>
      </div>
    </section>
  );
}
