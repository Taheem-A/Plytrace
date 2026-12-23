import { useState } from "react";
import {
  ArrowRight,
  FileUp,
  Search,
  Target,
  Check,
  Clock3,
  ChevronRight,
  RefreshCw,
} from "lucide-react";
import {
  api,
  go,
  openGame,
  pools,
  presets,
  tell,
  useData,
  when,
  type Context,
  type Detail,
  type Dict,
  type Game,
  type Library as List,
  type Report,
} from "./data";
import { Board } from "./Board";
export function Outcome({ g }: { g: Game }) {
  return <span className={"outcome " + g.outcome}>{g.outcome}</span>;
}
export function Meta({ g }: { g: Game }) {
  return (
    <span className="meta">
      {g.date || "Undated"} · {g.pool} {g.control} ·{" "}
      {g.rated === null
        ? "Rating status unknown"
        : g.rated
          ? "Rated"
          : "Unrated"}
    </span>
  );
}
export function Empty() {
  return (
    <div className="card empty">
      <FileUp />
      <h2>Start with a finished game</h2>
      <p>
        Sync public archives or paste a completed PGN. Review and practice are
        available between games only.
      </p>
      <button className="primary" onClick={() => go("import")}>
        Import a game <ArrowRight />
      </button>
    </div>
  );
}
export function Home({ status, tick }: Context) {
  const list = useData<List>("games", tick);
  const g = useData<Detail>(
    list?.games[0] ? "games/" + list.games[0].id : "",
    [list?.games[0]?.active, list?.games[0]?.done, list?.games[0]?.status].join(
      "/",
    ),
  );
  const report = useData<Report>("analytics?recent=true", Math.floor(tick / 5));
  const sync = status.sync;
  return (
    <>
      <div className="title">
        <h1>Study inbox</h1>
        <span className="meta">
          <RefreshCw />{" "}
          {sync.busy ? "Syncing…" : "Last sync " + when(sync.last)} · Next
          eligible {when(sync.next)}
        </span>
      </div>
      {sync.error && (
        <p className="warn">
          {sync.error} · <a href="#import">Import a PGN instead</a>
        </p>
      )}
      {status.engine.error && (
        <p className="warn">
          {status.engine.error} <a href="#settings">Engine settings</a>
        </p>
      )}
      {!list ? (
        "Loading games…"
      ) : !list.total ? (
        <Empty />
      ) : (
        g && (
          <>
            <div className="homegrid">
              <section className="card latest">
                <Board
                  fen={g.plies.at(-1)!.post}
                  side={g.side || "white"}
                  mini
                />
                <div className="stack">
                  <div className="row">
                    <span className="eyebrow">Latest game</span>
                    <Outcome g={g} />
                  </div>
                  <h2>
                    {g.side ? "vs. " : ""}
                    {g.opponent}
                  </h2>
                  <Meta g={g} />
                  <div>{g.opening}</div>
                  <small>
                    {g.side ? "Played " + g.side + " · " : ""}
                    {g.status || "Not analyzed"} · {g.done || 0}/{g.total}
                  </small>
                  <button className="primary" onClick={() => openGame(g.id)}>
                    Review game <ArrowRight />
                  </button>
                </div>
              </section>
              <section className="card pad stack">
                <div className="row">
                  <Target />
                  <b>Practice</b>
                </div>
                <h2>{status.due} due now</h2>
                {report && report.stats.n > 0 && (
                  <small>
                    Last {report.timeline.length} personal games ·{" "}
                    {report.stats.quality?.toFixed(1)} Move Quality across{" "}
                    {report.stats.n} scored moves
                  </small>
                )}
                {report?.examples.length ? (
                  <>
                    {report.examples.slice(0, 2).map((x) => (
                      <button
                        className="text"
                        key={x.game + "-" + x.ply}
                        onClick={() => openGame(x.game, x.ply)}
                      >
                        {x.move} · {x.tags[0] || x.label} vs. {x.opponent}
                        <ChevronRight />
                      </button>
                    ))}
                  </>
                ) : (
                  <p>Analyzed personal errors appear here for practice.</p>
                )}
                <a href="#practice" className="link">
                  Open practice <ArrowRight />
                </a>
              </section>
            </div>
            <div className="title">
              <h2>Recent games</h2>
              <a className="link" href="#library">
                All {list.total} games <ArrowRight />
              </a>
            </div>
            <GameRows games={list.games.slice(0, 7)} />
          </>
        )
      )}
    </>
  );
}
export function Picker({
  label,
  options,
  value,
  change,
}: {
  label: string;
  options: string[];
  value: string;
  change: (s: string) => void;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => change(e.target.value)}
    >
      {options.map((o) => (
        <option key={o} value={o}>
          {o || label}
        </option>
      ))}
    </select>
  );
}
export function Filters({
  filters,
  set,
  library = false,
}: {
  filters: Dict<string>;
  set: (f: Dict<string>) => void;
  library?: boolean;
}) {
  const update = (k: string, v: string) => set({ ...filters, [k]: v });
  return (
    <div className="filters">
      {library && (
        <label className="search">
          <Search />
          <input
            placeholder="Opponent or opening"
            value={filters.q || ""}
            onChange={(e) => update("q", e.target.value)}
          />
        </label>
      )}
      <Picker
        label="All pools"
        options={["", ...pools]}
        value={filters.pool || ""}
        change={(v) => update("pool", v)}
      />
      <Picker
        label="All review profiles"
        options={["", "Legacy", ...presets]}
        value={filters.profile || ""}
        change={(v) => update("profile", v)}
      />
      <Picker
        label="Both colors"
        options={["", "white", "black"]}
        value={filters.side || ""}
        change={(v) => update("side", v)}
      />
      <select
        aria-label="Rating status"
        value={filters.rated || ""}
        onChange={(e) => update("rated", e.target.value)}
      >
        <option value="">All ratings</option>
        <option value="1">Rated</option>
        <option value="0">Unrated</option>
      </select>
      {library && (
        <>
          <Picker
            label="All results"
            options={["", "Win", "Draw", "Loss", "Study"]}
            value={filters.outcome || ""}
            change={(v) => update("outcome", v)}
          />
          <Picker
            label="All statuses"
            options={[
              "",
              "Reviewed",
              "Unreviewed",
              "new",
              "queued",
              "running",
              "paused",
              "completed",
              "failed",
              "partial",
              "canceled",
              "stale",
              "blocked",
              "incompatible",
            ]}
            value={filters.status || ""}
            change={(v) => update("status", v)}
          />
        </>
      )}
      {["since", "until"].map((k) => (
        <label key={k}>
          {k === "since" ? "From" : "To"}{" "}
          <input
            type="date"
            value={filters[k] || ""}
            onChange={(e) => update(k, e.target.value)}
          />
        </label>
      ))}
      <button className="text" onClick={() => set({})}>
        Clear
      </button>
    </div>
  );
}
function GameRows({
  games,
  selected,
  toggle,
}: {
  games: Game[];
  selected?: number[];
  toggle?: (id: number) => void;
}) {
  return (
    <div className="card scroll">
      <table>
        <thead>
          <tr>
            {toggle && <th />}
            <th>Opponent</th>
            <th>Result</th>
            <th>Opening</th>
            <th>Time control</th>
            <th>Date</th>
            <th>Analysis</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {games.map((g) => (
            <tr key={g.id}>
              {toggle && (
                <td>
                  <input
                    type="checkbox"
                    aria-label={"Select " + g.opponent}
                    checked={selected?.includes(g.id)}
                    onChange={() => toggle(g.id)}
                  />
                </td>
              )}
              <td>
                <button className="text" onClick={() => openGame(g.id)}>
                  <i className={"color " + g.side} />
                  {g.opponent}{" "}
                  <span className="muted">
                    {g.side === "white" ? g.br : g.wr}
                  </span>
                </button>
                <small>
                  {g.side ? "Played " + g.side : "Study only"}
                  {g.reviewed ? " · Reviewed" : ""}
                </small>
              </td>
              <td>
                <Outcome g={g} />
              </td>
              <td className="wrap">{g.opening}</td>
              <td>
                {g.pool} · {g.control}
              </td>
              <td>{g.date || "—"}</td>
              <td>
                {g.preset}{" "}
                {g.status === "new" ? g.enrollment || g.status : g.status}{" "}
                {g.upgrade && <small>Upgrade · {g.upgrade}</small>}
                {g.status === "running" ? " " + g.done + "/" + g.total : ""}
              </td>
              <td>
                <button
                  className="icon"
                  aria-label={"Open game " + g.id}
                  onClick={() => openGame(g.id)}
                >
                  <ChevronRight />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function Library({ status, tick, refresh }: Context) {
  const [filters, set] = useState<Dict<string>>(() =>
      Object.fromEntries(
        new URLSearchParams(location.hash.split("?")[1] || ""),
      ),
    ),
    [page, jump] = useState(0),
    [selected, select] = useState<number[]>([]),
    [preset, choose] = useState(status.settings.preset);
  const data = useData<List>(
    "games?" + new URLSearchParams({ ...filters, page: String(page) }),
    tick,
  );
  return (
    <>
      <div className="title">
        <h1>Game library</h1>
        <span>{data?.total ?? "…"} games</span>
      </div>
      <Filters
        filters={filters}
        set={(f) => {
          set(f);
          jump(0);
          select([]);
        }}
        library
      />
      {filters.opening && <p>Opening · {filters.opening}</p>}
      <div className="row tools">
        <button
          onClick={() =>
            select(selected.length ? [] : data?.games.map((g) => g.id) || [])
          }
        >
          {selected.length ? "Clear selection" : "Select page"}
        </button>
        <Picker
          label="Analysis profile"
          options={presets}
          value={preset}
          change={choose}
        />
        <button
          className="primary"
          disabled={!selected.length || !!status.engine.error}
          onClick={async () => {
            await api("queue", { ids: selected, preset });
            select([]);
            refresh();
            tell("Analysis requested. Cached results are reused.");
          }}
        >
          Analyze {selected.length || ""}
        </button>
        <span className="grow" />
        <Picker
          label="Sort by"
          value={filters.sort || "Latest"}
          options={[
            "Latest",
            "Oldest",
            "Opponent",
            "Opening",
            "Result",
            "Length",
          ]}
          change={(sort) => {
            set({ ...filters, sort });
            jump(0);
          }}
        />
      </div>
      {!data ? (
        "Loading games…"
      ) : !data.total ? (
        <p>No games match. Clear filters or import a completed PGN.</p>
      ) : (
        <GameRows
          games={data.games}
          selected={selected}
          toggle={(id) =>
            select(
              selected.includes(id)
                ? selected.filter((x) => x !== id)
                : [...selected, id],
            )
          }
        />
      )}
      <div className="row tools">
        <button disabled={!page} onClick={() => jump(page - 1)}>
          Previous
        </button>
        Page {page + 1}
        <button
          disabled={(page + 1) * 30 >= (data?.total || 0)}
          onClick={() => jump(page + 1)}
        >
          Next
        </button>
      </div>
    </>
  );
}
export function Importer({ refresh, status }: Context) {
  const [text, set] = useState(""),
    [study, allow] = useState(false),
    [finished, confirm] = useState(false),
    [busy, wait] = useState(false),
    [items, results] = useState<
      { id: number; status: string; players: string; error: string }[]
    >([]);
  async function file(f?: File) {
    if (!f) return;
    if (f.size > 5000000) throw Error("Choose a PGN under 5 MB");
    set(
      new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
        await f.arrayBuffer(),
      ),
    );
    confirm(false);
    results([]);
  }
  return (
    <div className="narrow">
      <h1>Import PGN</h1>
      <p>Use exported, finished games only. Never use this tool during play.</p>
      <section
        className="card pad stack"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          file(e.dataTransfer.files[0]);
        }}
      >
        <label className="drop">
          <FileUp />
          Drop a PGN here or choose a file
          <input
            type="file"
            accept=".pgn,.txt"
            onChange={(e) => file(e.target.files?.[0])}
          />
        </label>
        <textarea
          rows={10}
          aria-label="PGN"
          placeholder="Paste one or more finished games…"
          value={text}
          onChange={(e) => {
            set(e.target.value);
            confirm(false);
            results([]);
          }}
        />
        <label>
          <input
            type="checkbox"
            checked={study}
            onChange={(e) => allow(e.target.checked)}
          />{" "}
          Keep games without {status.settings.username} for study only
        </label>
        <label>
          <input
            type="checkbox"
            checked={finished}
            onChange={(e) => confirm(e.target.checked)}
          />{" "}
          I confirm all games are finished.
        </label>
        <button
          className="primary"
          disabled={!text || !finished || busy}
          onClick={async () => {
            wait(true);
            try {
              results(await api("import", { text, study, finished }));
              refresh();
            } finally {
              wait(false);
            }
          }}
        >
          {busy ? <Clock3 /> : <Check />}Import games
        </button>
        {items.map((x, i) => (
          <div className="row" key={i}>
            {i + 1}. {x.status} · {x.players || x.error}
            {x.id && (
              <button onClick={() => openGame(x.id)}>
                Review <ArrowRight />
              </button>
            )}
          </div>
        ))}
      </section>
    </div>
  );
}
