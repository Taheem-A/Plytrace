import { useState } from "react";
import { Download, Activity } from "lucide-react";
import {
  api,
  openGame,
  presets,
  tell,
  when,
  type Context,
  type Engine,
} from "./data";
import { Picker } from "./Library";
export function Queue({ status, refresh }: Context) {
  return (
    <>
      <div className="title">
        <h1>Analysis queue</h1>
        <button
          disabled={!!status.engine.error}
          onClick={async () => {
            if (
              confirm(
                "Analyze every unqueued personal game? This may run for hours.",
              )
            ) {
              const ids = await api<number[]>("queue", { backlog: true });
              tell(ids.length + " games queued");
              refresh();
            }
          }}
        >
          Analyze entire backlog
        </button>
      </div>
      <p>
        One local worker · Changes take effect between decisions. Showing up to
        200 jobs.
      </p>
      {!status.queue.length && (
        <p>
          Choose games in the <a href="#library">library</a> to begin.
        </p>
      )}
      {status.queue.map((j) => (
        <div key={j.id} className="card pad job">
          <div>
            <button className="text" onClick={() => openGame(j.game)}>
              {j.opponent} · {j.kind}
            </button>
            <small>
              {j.nodes.toLocaleString()} nodes · {j.status}
            </small>
            {j.error && <p className="warn">{j.error}</p>}
          </div>
          <div>
            <progress value={j.done} max={j.total} />
            <small>
              {j.done}/{j.total} · {Math.round(j.elapsed)}s elapsed{" "}
              {j.done > 0 &&
                j.done < j.total &&
                " · ~" +
                  Math.ceil((j.elapsed / j.done) * (j.total - j.done)) +
                  "s left"}
            </small>
          </div>
          <div className="row">
            {(["queued", "running"].includes(j.status)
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
            Auto-analyze the latest 10 archive games
          </label>
          <p>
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
                  tell(r.error || r.name + " passed");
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
                        : 3000000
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
            Preview 100k · Standard 300k · Deep 1.5M nodes per search. Changes
            apply to new requests.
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
