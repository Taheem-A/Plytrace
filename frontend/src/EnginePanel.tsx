import { useState } from "react";
import {
  api,
  useData,
  pct,
  type Progress,
  type Status,
  type Score,
  type Job,
} from "./data";

export const targets: Record<string, number> = {
  Preview: 100000,
  Standard: 300000,
  Deep: 1500000,
  Quality: 10000000,
  Exhaustive: 30000000,
};

export function Live({ status, id }: { status: Status; id?: number }) {
  const l = status.live;
  if (!l || (id && l.id !== id)) return null;
  return (
    <small className="live">
      Game {l.game} · ply {l.ply + 1} · {l.phase} #{l.pass} ·{" "}
      {l.nodes?.toLocaleString() || "…"} / {l.target.toLocaleString()}{" "}
      {l.kind === "lc0" ? "visits" : "nodes"} · depth {l.depth ?? "—"} ·{" "}
      {l.time?.toFixed(1) ?? "—"} s
    </small>
  );
}

export function ReviewVersions({
  info,
  gid,
  status,
  refresh,
}: {
  info: Progress;
  gid: number;
  status: Status;
  refresh: () => void;
}) {
  const selected = info.reviews.find((r) => r.id === info.active);
  const next = info.reviews.find(
    (r) => r.id === (info.enrollment?.requested ?? info.reviews[0]?.id),
  );
  const caption = (j: Job) =>
    j.preset + " · " + (j.policy || "legacy") + " · #" + j.id;
  const act = async (path: string) => {
    await api(path, {});
    refresh();
  };
  return (
    <>
      {selected && <small>Showing {caption(selected)}</small>}
      {next && next.id !== info.active && (
        <div className="upgrade">
          <b>
            {next.preset} · {next.status} · {next.done}/{next.total}
          </b>
          <Live status={status} id={next.id} />
          {next.error && <p className="warn">{next.error}</p>}
          {["running", "queued"].includes(next.status) && (
            <button onClick={() => act("jobs/" + next.id + "/cancel")}>
              Cancel upgrade
            </button>
          )}
        </div>
      )}
      {info.enrollment?.problem && (
        <p className="warn">{info.enrollment.problem}</p>
      )}
      <details>
        <summary>Review history · {info.enrollment?.state || "study"}</summary>
        {info.reviews.map((j) => (
          <p key={j.id}>
            {caption(j)} · {j.status} · {j.nodes.toLocaleString()} target per
            root{" "}
            {j.status === "completed" && j.id !== info.active && (
              <button onClick={() => act("games/" + gid + "/activate/" + j.id)}>
                Show review #{j.id}
              </button>
            )}
          </p>
        ))}
        {info.enrollment && info.enrollment.state !== "excluded" ? (
          <button onClick={() => act("games/" + gid + "/exclude")}>
            Exclude from automatic analysis
          </button>
        ) : (
          <small>Use Analyze to include this game.</small>
        )}
      </details>
    </>
  );
}

type NeuralLine = {
  san: string[];
  visits: number;
  elapsed: number;
  wdl?: number[];
  mate: number | null;
  stop: string;
};
type Verification = {
  status: string;
  error?: string;
  config: {
    nodes: number;
    engine?: { name: string; state: string };
    pin: { network: string; binary: string; backend: string };
  };
  data?: {
    preferred: NeuralLine;
    restricted?: NeuralLine;
    reused: boolean;
    nativeLoss: number | null;
    notes: string[];
    limitation?: string;
  };
};
export function Neural({
  saved,
  status,
  primary,
  anchor,
  moves,
  gid,
  tick,
}: {
  status: Status;
  saved?: number;
  primary: number;
  anchor: number;
  moves: string[];
  gid: number;
  tick: number;
}) {
  const [job, set] = useState(0),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const available = !!(status.settings.lc0 || status.settings.weights);
  const result = useData<Verification>(
    job || saved ? "neural/" + (job || saved) : "",
    job ? tick : 0,
  );
  const data = result?.data,
    pin = result?.config.pin;
  if (!available && !saved) return null;
  return (
    <section className="neural">
      <button
        disabled={
          !available ||
          busy ||
          ["queued", "running"].includes(result?.status || "")
        }
        onClick={async () => {
          wait(true);
          fail("");
          try {
            set(
              await api<number>("games/" + gid + "/neural", {
                primary,
                anchor,
                moves,
              }),
            );
          } catch (e) {
            fail(String(e));
          } finally {
            wait(false);
          }
        }}
      >
        {available ? "Verify with Lc0" : "Saved Lc0 verification"}
      </button>
      <small>
        {result?.status || status.neural.state} · independent opinion
      </small>
      {job > 0 && <Live status={status} id={job} />}
      {(error || result?.error) && (
        <p className="warn">{error || result?.error}</p>
      )}
      {data && (
        <>
          <p>
            {result?.config.engine?.name} · {result?.config.engine?.state} ·{" "}
            {pin?.backend} · network {pin?.network.slice(0, 12)}
          </p>
          {[data.preferred, data.restricted].map(
            (r, i) =>
              r && (
                <p key={i}>
                  {i ? "Played" : "Preferred"} · {r.san.slice(0, 8).join(" ")} ·{" "}
                  {r.visits}/{result?.config.nodes} visits · {r.elapsed}s ·{" "}
                  {r.stop} · W/D/L {r.wdl?.join("/") || "—"}{" "}
                  {r.mate != null && " · mate " + r.mate}
                </p>
              ),
          )}
          <p>
            {data.limitation || "Lc0 loss " + pct(data.nativeLoss)}{" "}
            {data.reused && "· identical search reused"}
          </p>
          {data.notes.map((n) => (
            <p key={n}>{n}. Consider a Quality recheck.</p>
          ))}
        </>
      )}
    </section>
  );
}

export function Evidence({ s }: { s: Score }) {
  const tb = s.tablebase;
  return (
    <>
      {s.work && (
        <p>
          {s.confidence} · {s.work.nodes.toLocaleString()} nodes across all
          searches · {s.work.seconds.toFixed(2)} s. {s.unresolved?.join(", ")}
        </p>
      )}
      {s.searches?.map((r) => (
        <small key={r.limit}>
          {r.limit.toLocaleString()} per root · {r.reused ? "reused" : "paired"}{" "}
          · {r.reasons.join(", ") || "no escalation signals"}
        </small>
      ))}
      {tb && (
        <p>
          Syzygy · {tb.state} · {tb.hits} engine hits{" "}
          {tb.manifest?.sha.slice(0, 12)} {tb.limit}
          {tb.root && (
            <>
              {" "}
              · root WDL {tb.root.wdl} ({tb.root.rule}) · DTZ {tb.root.dtz} ·{" "}
              {Object.entries(tb.successors || {})
                .map(([u, r]) => u + " mover WDL " + r.moverWdl)
                .join(", ")}
            </>
          )}
        </p>
      )}
    </>
  );
}
