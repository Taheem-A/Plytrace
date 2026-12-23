import { useEffect, useState } from "react";
export type Dict<T = number> = Record<string, T>;
export type Side = "white" | "black";
export interface Settings {
  username: string;
  engine: string;
  threads: number;
  hash: number;
  custom: number;
  preset: string;
  auto: boolean;
  sync: boolean;
  agent: string;
}
export interface Engine {
  name: string;
  sha: string;
  networks: string[];
  source: string;
  error?: string;
}
export interface Job {
  id: number;
  game: number;
  status: string;
  kind: string;
  opponent: string;
  done: number;
  total: number;
  elapsed: number;
  error?: string;
  nodes: number;
}
export interface Status {
  settings: Settings;
  engine: Engine;
  queue: Job[];
  sync: {
    last: number;
    next: number;
    months: number;
    busy: boolean;
    error: string;
    skipped: { reason: string; n: number }[];
  };
  storage: string;
  cpu: number;
  memory: number;
  due: number;
  exercises: number;
}
export interface Game {
  id: number;
  white: string;
  black: string;
  wr: number;
  br: number;
  date: string;
  opponent: string;
  opening: string;
  outcome: string;
  result: string;
  reason: string;
  side: Side | null;
  pool: string;
  control: string;
  rated: number | null;
  reviewed: number;
  status: string;
  done: number;
  total: number;
  source: string;
  active: number;
}
export interface Ply {
  phase: string;
  history: string;
  pre: string;
  post: string;
  side: Side;
  san: string;
  num: string;
  uci: string;
  clock: number | null;
  spent: number | null;
  comment: string;
  terminal: string;
}
export interface Line {
  cp: number | null;
  mate: number | null;
  whiteCP: number | null;
  whiteMate: number | null;
  e: number | null;
  pv: string[];
  san: string[];
  facts: string[];
  depth: number;
  nodes: number;
  bound: boolean;
  interruptedBound?: Line;
  limit: number;
  seconds: number;
  nps: number;
  wdl: number[];
}
export interface Score {
  best: Line;
  played: Line;
  label: string;
  tags: string[];
  loss: number | null;
  cpLoss: number | null;
  alternatives: Line[];
  defenses?: Line[];
  refined: boolean;
  base: string;
  context: string;
  classifier: string;
  needsCheck: boolean;
  observation?: string;
  tactic?: string;
  subsets: string[];
  legal: number;
}
export interface Stats {
  quality: number | null;
  cp: number | null;
  loss: number | null;
  n: number;
  total: number;
  covered: number;
  labels: Dict;
  version: string;
  cpCount: number;
}
export interface Detail extends Game {
  plies: Ply[];
  scores: Record<number, Score>;
  notes: string;
  raw: string;
  start: string;
  stats: Record<Side, Stats>;
  config: { engine?: Engine; nodes: number; version: string };
  error: string;
}
export interface Example {
  game: number;
  ply: number;
  move: string;
  opponent: string;
  label: string;
  tags: string[];
  loss: number;
}
export interface Point {
  game: number;
  date: string;
  opponent: string;
  rating: number | null;
  quality: number | null;
  loss: number | null;
  n: number;
  blunders: number;
  mates: number;
}
export interface Report {
  timeline: Point[];
  stats: Stats;
  outcomes: Dict;
  current: number;
  rival: number;
  rivals: number;
  unscored: number;
  unreviewed: number;
  profiles: Dict;
  examples: Example[];
  phase: Dict<number[]>;
  pressure: Dict<number[]>;
  patterns: { name: string; n: number; examples: Example[] }[];
  openings: { name: string; n: number; stats: Stats; outcomes: Dict }[];
}
export type Library = { total: number; games: Game[] };
export type Context = { status: Status; refresh: () => void; tick: number };
export function tell(message: string) {
  window.dispatchEvent(new CustomEvent("notice", { detail: message }));
}
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Plytrace": "1" },
          body: JSON.stringify(body),
        },
  );
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail;
    throw Error(
      typeof d === "string"
        ? d
        : d?.[0]?.msg ||
            "Request failed (" + res.status + "). Check the local service.",
    );
  }
  return res.json();
}
export function useData<T>(path: string, tick = 0) {
  const [value, set] = useState<{ path: string; data: T }>();
  useEffect(() => {
    let current = true;
    if (path)
      api<T>(path)
        .then((data) => {
          if (current) set({ path, data });
        })
        .catch((e) => {
          if (current) tell(e.message);
        });
    return () => {
      current = false;
    };
  }, [path, tick]);
  return value?.path === path ? value.data : undefined;
}
export const when = (t: number) =>
  t
    ? new Date(t * 1000).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
export const pct = (x: number | null) =>
  x == null ? "—" : (x * 100).toFixed(1) + "%";
export const score = (l: Line, white = false) => {
  const m = white ? l.whiteMate : l.mate,
    c = white ? l.whiteCP : l.cp;
  return (
    (l.bound ? "bound " : "") +
    (m != null
      ? (m > 0 ? "+M" : "−M") + Math.abs(m)
      : c == null
        ? "—"
        : (c > 0 ? "+" : "") + (c / 100).toFixed(2))
  );
};
export function go(path: string) {
  location.hash = path;
}
export const openGame = (id: number, i?: number) =>
  go("review/" + id + (i == null ? "" : "/" + i));
export const presets = ["Preview", "Standard", "Deep", "Custom"];
export const pools = ["rapid", "blitz", "bullet", "daily", "unknown"];
export const opposite = (s: Side): Side => (s === "white" ? "black" : "white");
export const clock = (n: number | null) =>
  n == null
    ? "—"
    : Math.floor(n / 60) + ":" + String(Math.floor(n % 60)).padStart(2, "0");
export function quality(s: Stats) {
  return s.quality?.toFixed(1) ?? "—";
}
