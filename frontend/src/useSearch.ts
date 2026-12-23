import { useEffect, useState } from "react";
import { api, type Score, type Engine } from "./data";
type Result = {
  key: string;
  status: string;
  error?: string;
  score?: Score;
  nodes?: number;
  cached?: boolean;
  engine?: Engine;
};
export function useSearch(
  id: number,
  anchor: number,
  moves: string[],
  deep: boolean,
  attempt: number,
) {
  const line = moves.join(" "),
    key = [id, anchor, line, deep, attempt].join("/");
  const [result, update] = useState<Result>();
  useEffect(() => {
    if (!line && !deep) return;
    let active = true,
      timer: number;
    const run = async () => {
      try {
        const branch = line
          ? await api<{ id: number; cached: boolean }>(
              "games/" + id + "/explore",
              { anchor, moves: line.split(" "), deep },
            )
          : undefined;
        const jid =
          branch?.id ??
          (
            await api<number[]>("queue", {
              ids: [id],
              preset: "Deep",
              ply: anchor,
            })
          )[0];
        async function poll() {
          if (!active) return;
          try {
            const r = await api<Result>("focus/" + jid);
            if (!active) return;
            update({ ...r, key, cached: branch?.cached });
            if (["running", "queued"].includes(r.status))
              timer = window.setTimeout(poll, 400);
          } catch (e) {
            if (active)
              update({ key, status: "unavailable", error: String(e) });
          }
        }
        await poll();
      } catch (e) {
        if (active) update({ key, status: "unavailable", error: String(e) });
      }
    };
    timer = window.setTimeout(run, 160);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [key, id, anchor, line, deep]);
  return result?.key === key ? result : undefined;
}
