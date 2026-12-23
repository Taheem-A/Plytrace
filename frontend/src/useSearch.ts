import { useEffect, useState } from "react";
import { api, type Score, type Engine } from "./data";
export type Check = false | "Deep" | "Quality" | "Exhaustive";
type Result = {
  jid?: number;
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
  deep: Check,
  attempt: number,
  scope: string,
) {
  const line = moves.join(" "),
    key = [id, anchor, line, deep, attempt, scope].join("/");
  const [result, update] = useState<Result>();
  useEffect(() => {
    if (!line && !deep) return;
    const token = crypto.randomUUID();
    let current = 0;
    const release = () => {
      if (current)
        void api("focus/" + current + "/release", { token }).catch(() => {});
    };
    let active = true,
      timer: number;
    const run = async () => {
      try {
        const branch = line
          ? await api<{ id: number; cached: boolean }>(
              "games/" + id + "/explore",
              {
                token,
                anchor,
                moves: line.split(" "),
                preset: deep || undefined,
              },
            )
          : undefined;
        const jid =
          branch?.id ??
          (
            await api<number[]>("queue", {
              token,
              ids: [id],
              preset: deep,
              ply: anchor,
            })
          )[0];
        current = jid;
        if (!active) {
          release();
          return;
        }
        async function poll() {
          if (!active) return;
          try {
            const r = await api<Result>("focus/" + jid);
            if (!active) return;
            update({ ...r, key, jid, cached: branch?.cached });
            if (!["running", "queued"].includes(r.status)) current = 0;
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
    timer = window.setTimeout(run, deep ? 100 : 300);
    return () => {
      active = false;
      clearTimeout(timer);
      release();
    };
  }, [key, id, anchor, line, deep]);
  return result?.key === key ? result : undefined;
}
