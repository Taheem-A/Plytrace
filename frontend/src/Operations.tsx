import { Live, targets } from "./EnginePanel";
import { useState } from "react";
import { Download, Activity } from "lucide-react";
import {
  api,
  useData,
  type Status,
  openGame,
  presets,
  tell,
  when,
  type Context,
  type Engine,
} from "./data";
import { Picker } from "./Library";
export function Queue({ status, refresh, tick }: Context) {
  const [page, setPage] = useState(0),
    [preset, choose] = useState(status.settings.preset);
  const later = useData<Status>(page ? "status?page=" + page : "", tick);
  const list = page ? later?.queue || [] : status.queue;
  const c = status.coverage,
    n = c.backlog || 0;
  const workload = (
    (c.backlogPlies * (targets[preset] || status.settings.custom)) /
    1e9
  ).toFixed(2);
  const estimate =
    n +
    " personal games · " +
    preset +
    " · " +
    c.backlogPlies.toLocaleString() +
    " decisions · ~" +
    workload +
    "B target nodes for first preferred searches alone.";

  return (
    <>
      <div className="title">
        <h1>Analysis queue</h1>
        <button
          disabled={!n}
          onClick={async () => {
            if (
              confirm(
                estimate +
                  " Include them all? Paired searches and refinements can take days.",
              )
            ) {
              const ids = await api<number[]>("queue", {
                backlog: true,
                preset,
              });
              tell(ids.length + " games authorized");
              refresh();
            }
          }}
        >
          Analyze entire backlog
        </button>
      </div>
      <section className="card pad stack">
        <h2>Archive coverage · {c.eligible || 0} eligible games</h2>
        <div className="row">
          {[
            "available",
            "completed",
            "queued",
            "running",
            "pending",
            "authorized",
            "blocked",
            "paused",
            "partial",
            "failed",
            "excluded",
            "canceled",
            "incompatible",
            "historical",
            "waiting",
          ]
            .filter(
              (k) =>
                c[k] ||
                [
                  "available",
                  "queued",
                  "running",
                  "blocked",
                  "historical",
                ].includes(k),
            )
            .map((k) => (
              <span key={k}>
                {c[k] || 0}{" "}
                {k === "available"
                  ? "reviews visible"
                  : k === "completed"
                    ? "requests complete"
                    : k}
              </span>
            ))}
        </div>
        <small>
          {c.compatible || 0} match the current search policy and resources ·{" "}
          {c.samePreset || 0} at this preset including legacy · {status.catchup}{" "}
          archive months pending
        </small>
        {status.engine.error && <p className="warn">{status.engine.error}</p>}
        <div className="row">
          <Picker
            label="Backlog profile"
            options={presets}
            value={preset}
            change={choose}
          />
          <b>Unqueued backlog · {estimate}</b>
        </div>
        <small>
          Includes personal PGNs. Played roots, additional passes and candidates
          can multiply this work. Queued settings stay frozen.
        </small>
        <Live status={status} />
      </section>
      <div className="row">
        <p>
          One worker · {status.counts.queued || 0} queued ·{" "}
          {status.counts.running || 0} running · page {page + 1}
        </p>
        <button disabled={!page} onClick={() => setPage(page - 1)}>
          Previous
        </button>
        <button disabled={list.length < 200} onClick={() => setPage(page + 1)}>
          Next
        </button>
      </div>
      {!list.length && (
        <p>
          Choose games in the <a href="#library">library</a> to begin.
        </p>
      )}
      {list.map((j) => (
        <div key={j.id} className="card pad job">
          <div>
            <button className="text" onClick={() => openGame(j.game)}>
              {j.opponent} · {j.kind}
            </button>
            <small>
              {j.preset || "Lc0"} ·{" "}
              {j.policy || (j.kind === "lc0" ? "independent" : "legacy")} ·{" "}
              {j.nodes.toLocaleString()} {j.kind === "lc0" ? "visits" : "nodes"}{" "}
              target · {j.status}
              {j.delivered > 0 &&
                " · " +
                  j.delivered.toLocaleString() +
                  " across completed phases"}
              {j.stop_reason && " · " + j.stop_reason}
            </small>
            {j.error && <p className="warn">{j.error}</p>}
          </div>
          <div>
            <progress value={j.done} max={j.total} />
            <small>
              {j.done}/{j.total} · {Math.round(j.elapsed)}s recorded{" "}
              {j.done > 0 &&
                j.done < j.total &&
                " · ~" +
                  Math.ceil((j.elapsed / j.done) * (j.total - j.done)) +
                  "s left at this pace (variable)"}
            </small>
          </div>
          <div className="row">
            {(j.status === "blocked"
              ? ["pause", "cancel"]
              : ["queued", "running"].includes(j.status)
                ? ["first", "pause", "cancel"]
                : j.status === "paused"
                  ? ["resume", "cancel"]
                  : ["partial", "failed", "canceled"].includes(j.status)
                    ? ["retry"]
                    : []
            ).map((a) => (
              <button
                key={a}
                onClick={async () => {
                  await api("jobs/" + j.id + "/" + a, {});
                  refresh();
                }}
              >
                {a === "first" ? "Prioritize" : a}
              </button>
            ))}
          </div>
        </div>
      ))}
    </>
  );
}
export function SettingsPage({ status, refresh }: Context) {
  const [s, set] = useState(status.settings),
    [busy, wait] = useState(false);
  const { engine: e, sync } = status;
  async function save() {
    wait(true);
    try {
      await api("settings", s);
      tell("Settings saved");
      refresh();
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <div className="title">
        <h1>Settings</h1>
        <button className="primary" disabled={busy} onClick={save}>
          Save settings
        </button>
      </div>
      <div className="two">
        <section className="card pad stack">
          <h2>Public archive</h2>
          <label>
            Chess.com username
            <input
              value={s.username}
              onChange={(a) => set({ ...s, username: a.target.value })}
            />
          </label>
          <small>
            Changing profile keeps the old study data separate and pauses its
            active jobs.
          </small>
          <label>
            User agent
            <input
              value={s.agent}
              onChange={(a) => set({ ...s, agent: a.target.value })}
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={s.sync}
              onChange={(a) => set({ ...s, sync: a.target.checked })}
            />{" "}
            Check on startup and every 30 minutes
          </label>
          <label>
            <input
              type="checkbox"
              checked={s.auto}
              onChange={(a) => set({ ...s, auto: a.target.checked })}
            />{" "}
            Auto-analyze all newly imported archive games
          </label>
          <p>
            <a href="#queue">
              {status.coverage.backlog || 0} unqueued personal games · choose
              backlog
            </a>
            <br />
            Last month sync · {when(sync.last)}
            <br />
            Next eligible · {when(sync.next)}
            <br />
            Public data may lag by 12 hours or more.
          </p>
          {sync.error && <p className="warn">{sync.error}</p>}
          <button
            disabled={sync.busy}
            onClick={async () => {
              await api("sync?history=true", {});
              tell(
                "History import requested. Check the queue separately for analysis.",
              );
              refresh();
            }}
          >
            Import all history ({sync.months} months found)
          </button>
          {sync.skipped.map((x) => (
            <small key={x.reason}>
              {x.n} skipped · {x.reason}
            </small>
          ))}
          <details>
            <summary>Optional local engines &amp; tables</summary>
            <div className="stack">
              <p>
                Use trusted local files only. See README for required SHA-256
                pins. Save paths before testing.
              </p>
              <label>
                Syzygy directory
                <input
                  value={s.syzygy}
                  onChange={(a) => set({ ...s, syzygy: a.target.value })}
                />
              </label>
              <small className="wrap">
                {status.tables.state} {status.tables.error}{" "}
                {status.tables.sha && (
                  <>
                    · up to {status.tables.pieces} pieces · {status.tables.wdl}{" "}
                    WDL / {status.tables.dtz} DTZ files · manifest{" "}
                    {status.tables.sha}
                  </>
                )}{" "}
                · engine support {e.syzygySupported ? "yes" : "unconfirmed"} ·
                probe limit {e.options?.SyzygyProbeLimit ?? "off"}
              </small>
              <label>
                Lc0 executable
                <input
                  value={s.lc0}
                  onChange={(a) => set({ ...s, lc0: a.target.value })}
                />
              </label>
              <label>
                Network weights
                <input
                  value={s.weights}
                  onChange={(a) => set({ ...s, weights: a.target.value })}
                />
              </label>
              <button
                onClick={async () => {
                  await api("neural/probe", {});
                  tell("Inspection requested at next decision boundary");
                  refresh();
                }}
              >
                Inspect Lc0 backends
              </button>
              <small>
                {status.neural.name} · {status.neural.state}{" "}
                {status.neural.error}
              </small>
              <label>
                Backend
                <input
                  list="backends"
                  value={s.backend}
                  onChange={(a) => set({ ...s, backend: a.target.value })}
                />
              </label>
              <datalist id="backends">
                {status.neural.choices?.map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </datalist>
              <small>
                Available choices ·{" "}
                {status.neural.choices?.join(", ") || "inspect saved files"} ·
                device selected by backend. GPU status requires observed
                compute.
              </small>
              <div className="row">
                <label>
                  Visits per root
                  <input
                    type="number"
                    min="100"
                    max="200000"
                    value={s.visits}
                    onChange={(a) => set({ ...s, visits: +a.target.value })}
                  />
                </label>
                <label>
                  Seconds per root
                  <input
                    type="number"
                    min="1"
                    max="300"
                    value={s.lcSeconds}
                    onChange={(a) => set({ ...s, lcSeconds: +a.target.value })}
                  />
                </label>
              </div>
            </div>
          </details>
        </section>
        <section className="card pad stack">
          <h2>Local engine</h2>
          {e.error ? (
            <p className="warn">{e.error}</p>
          ) : (
            <>
              <b>{e.name} · CPU</b>
              <small className="wrap">
                {e.networks.join(", ")} · SHA-256 {e.sha}
              </small>
            </>
          )}
          <label>
            Trusted executable
            <input
              value={s.engine}
              onChange={(a) => set({ ...s, engine: a.target.value })}
            />
          </label>
          <small>
            Only verified builds can run. Save the path before testing.
          </small>
          <div className="row">
            <button
              disabled={busy}
              onClick={async () => {
                wait(true);
                try {
                  const r = await api<Engine>("probe", {});
                  tell(
                    r.busy
                      ? "Worker busy · try again between searches"
                      : r.error || r.name + " passed",
                  );
                  refresh();
                } finally {
                  wait(false);
                }
              }}
            >
              <Activity />
              Test engine
            </button>
            <button
              onClick={() =>
                set({ ...s, threads: 1, hash: 64, preset: "Preview" })
              }
            >
              Low resource
            </button>
          </div>
          <div className="row">
            {(["threads", "hash", "custom"] as const).map((k) => (
              <label key={k}>
                {k === "hash"
                  ? "Hash MiB"
                  : k === "custom"
                    ? "Custom nodes"
                    : "Threads"}
                <input
                  type="number"
                  min={k === "threads" ? 1 : k === "hash" ? 32 : 10000}
                  max={
                    k === "threads"
                      ? status.cpu
                      : k === "hash"
                        ? status.memory
                        : 100000000
                  }
                  value={s[k]}
                  onChange={(a) => set({ ...s, [k]: Number(a.target.value) })}
                />
              </label>
            ))}
          </div>
          <label>
            Default analysis{" "}
            <Picker
              label="Default analysis"
              value={s.preset}
              options={presets}
              change={(preset) => set({ ...s, preset })}
            />
          </label>
          <small>
            Preview 100k · Standard 300k · Deep 1.5M. Quality 10M → 30M → 50M.
            Exhaustive 30M → 50M → 100M. Each target is a fresh search per root.
            Applies to new requests.
          </small>
          <label>
            Interactive variations
            <Picker
              label="Interactive variations"
              value={s.interactive}
              options={presets.slice(0, 3)}
              change={(interactive) => set({ ...s, interactive })}
            />
          </label>
          <div className="row">
            <label>
              Custom refinement cap
              <input
                type="number"
                min={s.custom}
                max="100000000"
                value={s.customCap}
                onChange={(a) => set({ ...s, customCap: +a.target.value })}
              />
            </label>
            <label>
              Time cap in seconds
              <input
                type="number"
                min="0"
                max="7200"
                value={s.timeCap}
                onChange={(a) => set({ ...s, timeCap: +a.target.value })}
              />
            </label>
          </div>
          <small>
            Zero disables the time cap. Short searches may be unclassified. For
            plugged-in review try Quality, 6–8 threads and 1–2 GiB hash. Leave
            room for other apps. Preview keeps variations quick.
          </small>
        </section>
      </div>
      <section className="card pad stack">
        <h2>Storage & export</h2>
        <code>{status.storage}</code>
        <div className="row">
          <a className="button" href="/api/export/personal" download>
            <Download />
            Personal PGN + JSON
          </a>
          <a className="button" href="/api/export/backup" download>
            <Download />
            Full SQLite backup
          </a>
        </div>
        <small>
          Backups include every profile. See README for restore steps. Plytrace
          is independent and not affiliated with Chess.com.
        </small>
      </section>
    </>
  );
}
