import { Live, ReviewVersions, Neural, targets } from "./EnginePanel";
import type { Progress } from "./data";
import type { Check } from "./useSearch";
import { useState, useEffect, useRef, useLayoutEffect } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  FlipVertical2,
  ArrowLeft,
  PenLine,
  Eraser,
} from "lucide-react";
import {
  api,
  clock,
  opposite,
  presets,
  tell,
  useData,
  type Context,
  type Detail,
  type Library,
  type Side,
} from "./data";
import { Empty, Picker } from "./Library";
import { StudyBoard, type Frame } from "./StudyBoard";
import { Overview, Notes, Grade, Decision, impact } from "./Inspector";
import { Meter, Trajectory, value, trusted } from "./Trajectory";
import { useSearch } from "./useSearch";
export { impact };
export function Studio(ctx: Context & { id: number; start?: number }) {
  const list = useData<Library>(ctx.id ? "" : "games", ctx.id ? 0 : ctx.tick);
  const id = ctx.id || list?.games[0]?.id;
  const info = useData<Progress>(
    id ? "games/" + id + "/progress" : "",
    ctx.tick,
  );
  const job = info?.reviews.find((j) => j.id === info.active);
  const g = useData<Detail>(
    id && info ? "games/" + id : "",
    [
      info?.revision,
      job?.id,
      job?.done,
      job?.status === "completed",
      job?.error,
    ].join("/"),
  );
  return g && info ? (
    <Review info={info} key={g.id + info.revision} {...ctx} g={g} />
  ) : list && !list.total ? (
    <Empty />
  ) : (
    <p>
      Opening game… <a href="#library">Back to library</a>
    </p>
  );
}

type Trail = { anchor: number; frames: Frame[]; cursor: number };
type Tutorial = {
  scoreKey: string;
  kind: "played" | "best";
  frames: Frame[];
  cursor: number;
};
function Review({
  info,
  tick,
  g,
  start,
  status,
  refresh,
}: Context & { info: Progress; g: Detail; start?: number }) {
  const ps = g.plies,
    total = ps.length;
  const [n, index] = useState(
      start === undefined ? 0 : Math.min(total, Math.max(1, start + 1)) || 0,
    ),
    [before, pre] = useState(false),
    [side, flip] = useState<Side>(g.side || "white");
  const [preset, choose] = useState(status.settings.preset),
    [tab, open] = useState(start === undefined ? "Overview" : "Decision"),
    [compactMoves, list] = useState(false);
  const [mine, filter] = useState(false),
    [guided, guide] = useState(false),
    [subset, restrict] = useState<{ ids: number[]; name: string }>();
  const [trail, branch] = useState<Trail>(),
    [tutorial, explain] = useState<Tutorial>(),
    [blind, hide] = useState(false),
    [guess, pick] = useState("");
  const [pen, annotate] = useState(false),
    [clear, erase] = useState(0),
    [overlay, draw] = useState(true),
    [deep, check] = useState<Check>(false),
    [attempt, retry] = useState(0);
  const request = useRef(0),
    active = useRef<HTMLButtonElement>(null),
    inspector = useRef<HTMLDivElement>(null);
  const i = Math.max(0, n - 1),
    gameP = ps[i],
    played = trail?.frames.slice(0, trail.cursor) || [],
    p = trail ? played.at(-1) : gameP;
  const anchor = trail?.anchor ?? i,
    prefix = played.slice(0, -1).map((f) => f.uci);
  const work = useSearch(
    g.id,
    anchor,
    played.map((f) => f.uci),
    deep,
    attempt,
    JSON.stringify([
      info.revision,
      status.settings.interactive,
      status.settings.engine,
      status.settings.threads,
      status.settings.hash,
      status.settings.timeCap,
      status.tables.sha,
    ]),
  );
  const separate = !!trail || deep,
    s = separate ? work?.score : g.scores[i];
  const scoreKey = [
    i,
    g.active,
    trail?.cursor,
    deep,
    s?.best.pv.join(","),
    s?.played.pv.join(","),
  ].join(":");
  const lesson = tutorial?.scoreKey === scoreKey ? tutorial : undefined;
  const turns = ps.map((p, k) => ({ p, k, s: g.scores[k] }));
  const errors = turns
    .filter((t) => (!g.side || t.p.side === g.side) && impact(t.s) > 0.1)
    .map((t) => t.k + 1);
  const prev = errors.filter((k) => k < n).at(-1),
    next = errors.find((k) => k > n);
  const filtered = turns.filter(
    (t) =>
      (!mine || g.side === t.p.side) && (!subset || subset.ids.includes(t.k)),
  );
  const shown = guided
    ? filtered
        .filter((t) => impact(t.s) > 0.05)
        .sort((a, b) => impact(b.s) - impact(a.s))
    : filtered;
  function reset() {
    request.current++;
    explain(undefined);
    hide(false);
    pick("");
    check(false);
    pre(false);
    list(false);
    annotate(false);
  }
  function all() {
    guide(false);
    filter(false);
    restrict(undefined);
  }
  function jump(x: number, keep = false) {
    reset();
    branch(undefined);
    index(x);
    open(x ? "Decision" : "Overview");
    if (!keep && !shown.some((t) => t.k + 1 === x)) all();
  }
  function select(ids: number[], name: string) {
    all();
    restrict({ ids, name });
    jump(ids[0] + 1, true);
  }
  function back() {
    reset();
    pre(before);
    branch(undefined);
    open(n ? "Decision" : "Overview");
  }
  function seek(k: number) {
    if (!trail) return;
    reset();
    pre(before);
    branch({ ...trail, cursor: k });
    open("Decision");
  }
  function step(delta: number) {
    request.current++;
    if (lesson)
      explain({
        ...lesson,
        cursor: Math.min(
          lesson.frames.length,
          Math.max(0, lesson.cursor + delta),
        ),
      });
    else if (trail)
      seek(Math.min(trail.frames.length, Math.max(0, trail.cursor + delta)));
    else if (before && delta > 0) pre(false);
    else jump(Math.max(0, Math.min(total, n + delta - (before ? 1 : 0))));
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        blind ||
        e.defaultPrevented ||
        e.ctrlKey ||
        e.altKey ||
        e.metaKey ||
        (e.target as HTMLElement).matches("input,textarea,select")
      )
        return;
      if ((e.target as HTMLElement).closest(".promotion")) return;
      if (e.key === "ArrowRight") step(1);
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "Home") jump(0);
      else if (e.key === "End") jump(total);
      else if (e.key === "Escape") back();
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  useLayoutEffect(() => {
    const el = active.current;
    if (el?.parentElement) {
      const parent = el.parentElement;
      parent.scrollTop =
        el.offsetTop - parent.clientHeight / 2 + el.offsetHeight / 2;
    }
  }, [n, mine, guided, subset, compactMoves, shown.length, blind]);
  useLayoutEffect(() => {
    if (inspector.current) inspector.current.scrollTop = 0;
  }, [n, tab, trail, lesson?.kind, blind]);
  const displayed = n - Number((before || blind) && n > 0);
  const mainLast = ps[displayed - 1];
  const frame = lesson?.frames[lesson.cursor - 1],
    future = lesson?.frames[lesson.cursor];
  const last = lesson
    ? (frame ?? (trail ? (played.at(-2) ?? ps[anchor - 1]) : ps[i - 1]))
    : trail
      ? (played.at(-1) ?? ps[anchor - 1])
      : mainLast;
  const fen = last?.post || g.start;
  const observed = frame?.post === fen ? frame.observed : undefined;
  const evidence =
    observed ?? (future?.pre === fen ? future.preview : undefined);
  const comparison =
    before && !trail && !lesson && !blind && s && trusted(s) && p?.pre === fen
      ? {
          kind: "comparison",
          reason: "Same-root candidates",
          arrows: [
            ...new Set([s.best.pv[0].slice(0, 4), s.played.pv[0].slice(0, 4)]),
          ],
          targets: [],
        }
      : undefined;
  const v = lesson
    ? lesson.cursor < 2
      ? value(
          lesson.cursor ? trusted(s)?.[lesson.kind] : trusted(s)?.best,
          frame,
        )
      : value(undefined, frame)
    : trail
      ? value(
          played.length
            ? trusted(s)?.played
            : anchor
              ? trusted(g.scores[anchor - 1])?.played
              : trusted(g.scores[0])?.best,
          last,
        )
      : deep
        ? value(before ? trusted(s)?.best : trusted(s)?.played, last)
        : displayed
          ? value(trusted(g.scores[displayed - 1])?.played, last)
          : value(trusted(g.scores[0])?.best);
  async function legal(root: number, path: string[], moves: string[]) {
    const k = ++request.current;
    try {
      const { frames } = await api<{ frames: Frame[] }>(
        "games/" + g.id + "/line",
        { ply: root, prefix: path, moves },
      );
      if (request.current !== k) return;
      if (
        frames.length !== moves.length ||
        frames.some(
          (f, j) =>
            f.uci !== moves[j] ||
            f.index !== j ||
            f.root !== frames[0].root ||
            f.line !== frames[0].line ||
            (j && frames[j - 1].post !== f.pre),
        )
      )
        throw Error("Line mismatch");
      return frames;
    } catch (e) {
      if (request.current === k) tell(String(e));
    }
  }
  async function show(kind: Tutorial["kind"]) {
    if (!s || !p) return;
    const frames = await legal(anchor, prefix, s[kind].pv);
    if (frames && frames[0].pre === p.pre && frames[0].root === p.history) {
      explain({ kind, frames, scoreKey, cursor: 0 });
      draw(true);
      list(false);
    }
  }
  async function move(u: string) {
    if (blind) {
      pick(u);
      return;
    }
    let root = lesson || trail ? anchor : displayed;
    const path = lesson
      ? [...prefix, ...lesson.frames.slice(0, lesson.cursor).map((f) => f.uci)]
      : played.map((f) => f.uci);
    while (path.length && ps[root]?.uci === path[0]) {
      root++;
      path.shift();
    }
    if (!path.length && ps[root]?.uci === u) {
      jump(root + 1);
      return;
    }
    if (path.length >= 64) {
      tell("Study lines are limited to 64 plies.");
      return;
    }
    const frames = await legal(root, [], [...path, u]);
    if (!frames || frames.at(-1)?.pre !== fen) return;
    const wasBefore = before;
    reset();
    pre(wasBefore);
    open("Decision");
    branch({ anchor: root, frames, cursor: frames.length });
  }
  useLayoutEffect(() => {
    const strip = inspector.current?.querySelector<HTMLElement>(".crumbs");
    const selected = strip?.querySelector<HTMLElement>("[aria-current]");
    if (strip && selected)
      strip.scrollLeft +=
        selected.getBoundingClientRect().left -
        strip.getBoundingClientRect().left -
        strip.clientWidth / 2;
  }, [lesson, trail]);
  const clockAt = (c: Side) =>
    clock(
      ps
        .slice(0, trail?.anchor ?? displayed)
        .filter((x) => x.side === c)
        .at(-1)?.clock ?? null,
    );
  const name = (c: Side) => (
    <span title={g[c]} className="identity">
      <i className={"color " + c} />
      {g[c]}{" "}
      <small>
        {(c === "white" ? g.wr : g.br) || "—"} {g.side === c && "· You"}
      </small>
    </span>
  );
  const position = blind
    ? "Find a move"
    : lesson
      ? "Illustration"
      : trail
        ? "Variation"
        : last
          ? "After " + last.num + last.san
          : "Starting position";
  const line = lesson || trail;
  const transport = (
    <div className="transport">
      {(
        [
          [ChevronsLeft, "Start", () => jump(0)],
          [ChevronLeft, "Previous", () => step(-1)],
          [ChevronRight, "Next", () => step(1)],
          [ChevronsRight, "End", () => jump(total)],
          [FlipVertical2, "Flip board", () => flip(opposite(side))],
        ] as const
      ).map(([Icon, label, fn]) => (
        <button key={label} aria-label={label} title={label} onClick={fn}>
          <Icon />
        </button>
      ))}
    </div>
  );
  return (
    <div className="workbench">
      <div className="gameHead">
        <a href="#library" aria-label="Back to library">
          <ArrowLeft />
        </a>
        <div className="match">
          <div>
            {name("white")} <b>{g.result}</b> {name("black")}
          </div>
          <div
            className="gameMeta"
            title={[g.date, g.reason, g.opening].join(" · ")}
          >
            {[
              g.pool,
              g.control,
              g.date,
              g.reason,
              g.opening || "Opening unknown",
            ]
              .filter(Boolean)
              .join(" · ")}
          </div>
        </div>
        <small
          className="progressText"
          title={g.error || status.engine.error || g.status}
        >
          {g.reviewed ? "Reviewed · " : ""}
          {g.config?.settings?.preset}{" "}
          {info.reviews.find((r) => r.id === g.active)?.status ||
            g.status ||
            "Not analyzed"}{" "}
          {g.active && String(g.done) + "/" + total}
          {info.reviews
            .filter(
              (j) => j.id === info.enrollment?.requested && j.id !== g.active,
            )
            .map((j) => (
              <span key={j.id}>
                <br />
                {j.preset} · {j.status} {j.done}/{j.total}
              </span>
            ))}
        </small>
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
      <div className={"desk " + (compactMoves ? "listing" : "")}>
        <section className="arena">
          {!blind ? (
            <Meter
              v={v}
              pending={
                lesson
                  ? "Illustration · unscored"
                  : separate && p && !work?.error && !s
                    ? "Analyzing…"
                    : undefined
              }
            />
          ) : (
            <strong>Find a move for {gameP.side}</strong>
          )}
          <StudyBoard
            fen={fen}
            position={position + fen + side}
            side={side}
            last={last}
            choose={move}
            evidence={overlay ? (evidence ?? comparison) : undefined}
            pen={pen}
            clear={clear}
            terminal={!!last?.terminal}
          />
          {!blind ? (
            <Trajectory g={g} n={displayed} jump={jump} />
          ) : (
            <p>Choose a legal move on the board.</p>
          )}
          <div className="boardTools">
            <span className="position">
              {pen ? "Pen · tap two squares" : position}
            </span>
            <small>
              {clockAt("white")} / {clockAt("black")}
            </small>
            <button
              title="Right-drag an arrow or right-click a square. In pen mode tap two squares."
              aria-label="Annotation mode"
              aria-pressed={pen}
              onClick={() => {
                annotate(!pen);
              }}
            >
              <PenLine />
            </button>
            <button
              title="Clear annotations"
              aria-label="Clear annotations"
              onClick={() => erase(clear + 1)}
            >
              <Eraser />
            </button>
          </div>
        </section>
        {!blind && (
          <div className="mobileNav">
            {transport}
            <button onClick={() => list(!compactMoves)}>
              {compactMoves ? "Details" : "Moves"}
            </button>
          </div>
        )}
        {!blind && (
          <section className="ledger">
            {transport}
            <div className="subtabs">
              <button
                aria-pressed={!guided}
                onClick={() => {
                  all();
                  if (tab === "Notes") open(n ? "Decision" : "Overview");
                }}
              >
                Moves
              </button>
              <button
                aria-pressed={guided}
                onClick={() => {
                  restrict(undefined);
                  guide(true);
                  filter(!!g.side);
                }}
              >
                Decisions
              </button>
            </div>
            <div className="between selection">
              {subset ? (
                <button onClick={all}>{subset.name} ×</button>
              ) : g.side ? (
                <label>
                  <input
                    type="checkbox"
                    checked={mine}
                    onChange={(e) => {
                      filter(e.target.checked);
                      if (e.target.checked && gameP.side !== g.side) {
                        const t = turns.find((t) => t.p.side === g.side);
                        if (t) jump(t.k + 1, true);
                      }
                    }}
                  />{" "}
                  My moves only
                </label>
              ) : (
                <b>Mainline</b>
              )}
              <small>{shown.length} plies</small>
            </div>
            <div
              className={"record " + (guided || mine || subset ? "one" : "")}
              aria-label="Recorded moves"
            >
              {shown.map(({ p: x, k, s: r }) => (
                <button
                  key={k}
                  title={[
                    x.num + x.san,
                    r?.label || "Not analyzed",
                    clock(x.clock),
                  ].join(" · ")}
                  aria-label={"Ply " + (k + 1)}
                  ref={k === n - 1 ? active : null}
                  aria-current={k === n - 1 ? "step" : undefined}
                  style={
                    !(mine || guided || subset) && x.side === "black"
                      ? { gridColumn: 2 }
                      : undefined
                  }
                  onClick={() => jump(k + 1, true)}
                >
                  <small>{x.num}</small>
                  <b>{x.san}</b>
                  <Grade
                    label={r?.label}
                    compact={!(guided || mine || subset)}
                  />
                </button>
              ))}
              {!shown.length && <p>No matching moves yet.</p>}
            </div>
            <div className="keyMoves">
              <button
                aria-label="Previous key decision"
                disabled={!prev}
                onClick={() => jump(prev!)}
              >
                <ChevronLeft />
              </button>
              <small>{g.side ? "My key moves" : "Key moves"}</small>
              <button
                aria-label="Next key decision"
                disabled={!next}
                onClick={() => jump(next!)}
              >
                <ChevronRight />
              </button>
            </div>
          </section>
        )}
        <section className={"inspect " + (blind ? "quiz" : "")}>
          {blind ? (
            <>
              <h2>Guess the move</h2>
              <p>Your choice · {guess || "Choose on board"}</p>
              <button
                onClick={() => {
                  hide(false);
                  pre(false);
                }}
              >
                Reveal comparison
              </button>
            </>
          ) : (
            <>
              <div className="viewTabs">
                {["Overview", "Decision", "Notes"].map((t) => (
                  <button
                    key={t}
                    aria-pressed={tab === t}
                    onClick={() => {
                      request.current++;
                      if (t === "Overview") back();
                      if (t === "Decision" && !n && !trail) jump(1);
                      open(t);
                    }}
                  >
                    {t}
                  </button>
                ))}
              </div>
              <div className="readout" ref={inspector}>
                {status.engine.error && (
                  <p className="warn">{status.engine.error}</p>
                )}
                {g.error && <p className="warn">{g.error}</p>}
                <div hidden={tab !== "Notes"}>
                  <Notes g={g} refresh={refresh} />
                </div>
                {tab === "Overview" && (
                  <>
                    <Overview g={g} select={select} />
                    <ReviewVersions
                      gid={g.id}
                      info={info}
                      status={status}
                      refresh={refresh}
                    />
                  </>
                )}
                {tab === "Decision" && (
                  <>
                    {line && (
                      <div className="trail">
                        <div className="between">
                          <b>
                            {lesson
                              ? "Illustrative line"
                              : "Variation · " +
                                (anchor
                                  ? ps[anchor - 1].num + ps[anchor - 1].san
                                  : "Start")}
                          </b>
                          {lesson ? (
                            <button
                              onClick={() => {
                                request.current++;
                                explain(undefined);
                              }}
                            >
                              {trail ? "Return to variation" : "Mainline"}
                            </button>
                          ) : (
                            <button onClick={back}>Return to game</button>
                          )}
                        </div>
                        {lesson && (
                          <div className="subtabs">
                            <button
                              aria-pressed={lesson.kind === "played"}
                              onClick={() => show("played")}
                            >
                              Played line
                            </button>
                            {s?.best.pv[0] !== s?.played.pv[0] && (
                              <button
                                aria-pressed={lesson.kind === "best"}
                                onClick={() => show("best")}
                              >
                                {s?.loss == null
                                  ? "Candidate line"
                                  : "Better line"}
                              </button>
                            )}
                          </div>
                        )}
                        <div className="crumbs">
                          {line.frames.map((f, k) => (
                            <button
                              key={k}
                              aria-current={
                                k + 1 === line.cursor ? "step" : undefined
                              }
                              onClick={() =>
                                lesson
                                  ? explain({ ...lesson, cursor: k + 1 })
                                  : seek(k + 1)
                              }
                            >
                              {f.num}
                              {f.san}
                            </button>
                          ))}
                        </div>
                        <div className="between">
                          <button
                            disabled={!line.cursor}
                            onClick={() => step(-1)}
                          >
                            Back
                          </button>
                          <small>
                            {line.cursor} / {line.frames.length}
                          </small>
                          <button
                            disabled={line.cursor === line.frames.length}
                            onClick={() => step(1)}
                          >
                            Forward
                          </button>
                        </div>
                        {lesson && (
                          <>
                            <label>
                              <input
                                type="checkbox"
                                checked={overlay}
                                onChange={(e) => draw(e.target.checked)}
                              />{" "}
                              Show evidence
                            </label>
                            <p>
                              {evidence
                                ? (observed
                                    ? "On board · "
                                    : "Dashed preview · ") + evidence.reason
                                : "End of illustration."}
                            </p>
                            {trail && (
                              <button onClick={back}>Return to game</button>
                            )}
                          </>
                        )}
                      </div>
                    )}
                    {p && (
                      <>
                        {separate && (
                          <div className="between">
                            <small className="searchState">
                              {deep
                                ? deep + " check"
                                : status.settings.interactive}{" "}
                              ·{" "}
                              {work?.cached
                                ? "cached"
                                : work?.status || "pending"}{" "}
                              ·{" "}
                              {work?.nodes?.toLocaleString() ||
                                targets[
                                  deep || status.settings.interactive
                                ]?.toLocaleString()}{" "}
                              nodes · separate
                            </small>
                            {deep && (
                              <button
                                onClick={() => {
                                  check(false);
                                  explain(undefined);
                                }}
                              >
                                {trail
                                  ? status.settings.interactive
                                  : "Use game result"}
                              </button>
                            )}
                          </div>
                        )}
                        {work?.jid && <Live status={status} id={work.jid} />}
                        {work?.error && (
                          <p>
                            {work.error}{" "}
                            <button onClick={() => retry(attempt + 1)}>
                              Retry
                            </button>
                          </p>
                        )}
                        {comparison && (
                          <label>
                            <input
                              type="checkbox"
                              checked={overlay}
                              onChange={(e) => draw(e.target.checked)}
                            />{" "}
                            Compare · teal preferred
                            {comparison.arrows.length > 1
                              ? " / violet played"
                              : ""}
                          </label>
                        )}
                        {guess && <small>Your choice · {guess}</small>}
                        <Decision
                          p={p}
                          s={s}
                          engine={separate ? work?.engine : g.config?.engine}
                          show={show}
                          guess={
                            !trail && !lesson
                              ? () => {
                                  reset();
                                  hide(true);
                                }
                              : undefined
                          }
                        />
                        <div className="actions">
                          {!lesson && !trail && (
                            <button
                              onClick={() => {
                                request.current++;
                                draw(true);
                                pre(!before);
                              }}
                            >
                              {before ? "After move" : "Compare before move"}
                            </button>
                          )}
                          {!deep && !lesson && (
                            <button
                              disabled={!!status.engine.error}
                              onClick={() => {
                                check("Deep");
                                retry(attempt + 1);
                              }}
                            >
                              Deep check
                            </button>
                          )}
                          {!lesson &&
                            (["Quality", "Exhaustive"] as const).map((name) => (
                              <button
                                key={name}
                                disabled={
                                  !!status.engine.error || deep === name
                                }
                                onClick={() => {
                                  check(name);
                                  retry(attempt + 1);
                                }}
                              >
                                {name} check
                              </button>
                            ))}
                        </div>
                        {s && !lesson && (
                          <Neural
                            key={scoreKey + "-" + work?.jid}
                            gid={g.id}
                            anchor={anchor}
                            moves={played.map((f) => f.uci)}
                            saved={
                              info.verifications?.find(
                                (r) =>
                                  r.source ===
                                    (separate ? work?.jid : g.active) &&
                                  r.target === anchor,
                              )?.id
                            }
                            primary={separate ? work!.jid! : g.active}
                            status={status}
                            tick={tick}
                          />
                        )}
                        {!trail && n === total && (
                          <p>
                            {[g.reason, g.result].filter(Boolean).join(" · ")}
                          </p>
                        )}
                      </>
                    )}
                  </>
                )}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
