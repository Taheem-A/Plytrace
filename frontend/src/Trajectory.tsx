import { useId, useState } from "react";
import type { Detail, Line, Ply, Score } from "./data";

export const scale = (cp: number) =>
  Math.asinh(Math.max(-1200, Math.min(1200, cp)) / 40) / Math.asinh(30);
export type Value = { text: string; y: number; mate?: boolean; clip?: boolean };
export function value(line?: Line, p?: Ply): Value | undefined {
  if (p?.terminal) {
    if (p.terminal === "CHECKMATE")
      return {
        y: p.side === "white" ? 1 : -1,
        text: (p.side === "white" ? "White" : "Black") + " mates",
        mate: true,
      };
    return {
      y: 0,
      text: "Draw · " + p.terminal.toLowerCase().replaceAll("_", " "),
    };
  }
  if (!line || line.bound) return;
  const { whiteMate: m, whiteCP: c } = line;
  if (m != null)
    return {
      text: (m > 0 ? "White +M" : "Black −M") + Math.abs(m),
      mate: true,
      y: Math.sign(m),
    };
  if (c != null)
    return {
      text:
        (c > 0 ? "White +" : c < 0 ? "Black −" : "Equal ") +
        (Math.abs(c) / 100).toFixed(2),
      y: scale(c),
      clip: Math.abs(c) > 1200,
    };
}
export function trusted(s?: Score) {
  return s?.loss != null ? s : undefined;
}
export function samples(g: Detail) {
  return [
    value(trusted(g.scores[0])?.best),
    ...g.plies.map((p, i) => value(trusted(g.scores[i])?.played, p)),
  ];
}
export function Meter({ v, pending }: { v?: Value; pending?: string }) {
  return (
    <div
      className="balance"
      title="White POV · compressed ±12 pawn scale, not a win probability"
    >
      <div style={{ width: 50 + (v?.y ?? 0) * 49 + "%" }} />
      <span>White</span>
      <strong>{v?.text || pending || "Not scored"}</strong>
      <span>Black</span>
    </div>
  );
}
export function curves(points: (Value | undefined)[]) {
  const chunks: { path: string; first: number; last: number }[] = [];
  let prev: Value | undefined;
  points.forEach((v, i) => {
    if (v) {
      const x = (i * 1000) / (points.length - 1),
        y = 50 - v.y * 43;
      if (!prev) chunks.push({ path: "M" + x + " " + y, first: x, last: x });
      else {
        const run = chunks[chunks.length - 1],
          mid = (x + run.last) / 2;
        run.path +=
          " C" +
          mid +
          " " +
          (50 - prev.y * 43) +
          " " +
          mid +
          " " +
          y +
          " " +
          x +
          " " +
          y;
        run.last = x;
      }
    }
    prev = v;
  });
  return chunks;
}
export function Trajectory({
  g,
  n,
  jump,
}: {
  g: Detail;
  n: number;
  jump: (x: number) => void;
}) {
  const id = useId(),
    points = samples(g),
    last = g.plies.length;
  const [hover, set] = useState<number>();
  const i = hover ?? n,
    p = g.plies[i - 1],
    v = points[i],
    name =
      (p ? p.num + p.san : "Start") +
      " · " +
      (v?.text || "Not scored") +
      (v?.clip ? " (clipped)" : "");
  const at = (i: number) => (i * 100) / last + "%";
  function snap(e: React.PointerEvent | React.MouseEvent) {
    const r = e.currentTarget.getBoundingClientRect();
    return Math.min(
      last,
      Math.max(0, Math.round((last * (e.clientX - r.left)) / r.width)),
    );
  }
  const paths = curves(points);
  return (
    <div className="trajectory">
      <div className="chartTitle">
        <b>{name}</b>
        <small title="Display only · asinh(cp / 40), clipped beyond ±12 pawns">
          asinh · ±12 cap
        </small>
      </div>
      <div
        className="signal"
        role="slider"
        aria-label="Mainline evaluation"
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={i}
        aria-valuetext={name}
        tabIndex={0}
        onPointerMove={(e) => set(snap(e))}
        onPointerLeave={() => set(undefined)}
        onBlur={() => set(undefined)}
        onClick={(e) => {
          set(undefined);
          jump(snap(e));
        }}
        onKeyDown={(e) => {
          const dest: Record<string, number> = {
            ArrowRight: i + 1,
            ArrowUp: i + 1,
            ArrowLeft: i - 1,
            ArrowDown: i - 1,
            Home: 0,
            End: last,
            Enter: i,
            " ": i,
          };
          if (e.key in dest) {
            e.stopPropagation();
            e.preventDefault();
            set(undefined);
            jump(Math.max(0, Math.min(last, dest[e.key])));
          }
        }}
      >
        <svg
          preserveAspectRatio="none"
          viewBox="0 0 1000 100"
          width="100%"
          height="100%"
          aria-hidden="true"
        >
          <defs>
            <clipPath id={id}>
              <rect width={1000} height={50} />
            </clipPath>
          </defs>
          {paths.map(({ path, first, last }) => (
            <g key={first}>
              <path
                d={path + " L" + last + " 50 H" + first + " Z"}
                fill="#25343b"
              />
              <path
                d={path + " L" + last + " 50 H" + first + " Z"}
                fill="#fffdf3"
                clipPath={"url(#" + id + ")"}
              />
              <path
                d={path}
                stroke="#0b5955"
                fill="none"
                strokeWidth="1.6"
                vectorEffect="non-scaling-stroke"
              />
            </g>
          ))}
          <path
            vectorEffect="non-scaling-stroke"
            strokeWidth={1}
            stroke="#526062"
            strokeDasharray="6 4"
            d="M0 50H1000"
          />
        </svg>
        {[-300, -50, 50, 300].map((t) => (
          <span key={t} style={{ top: 50 - scale(t) * 43 + "%" }}>
            {t > 0 ? "+" : "−"}
            {Math.abs(t) / 100}
          </span>
        ))}
        {points.map((s, k) =>
          s &&
          (s.mate || s.clip
            ? !points
                .slice(Math.max(0, k - Math.ceil(last / 20)), k)
                .some((a) => a?.mate || a?.clip)
            : !points[k - 1] && !points[k + 1]) ? (
            <b
              key={k}
              className="mark"
              style={{ left: at(k), top: 50 - 43 * s.y + "%" }}
            >
              {s.mate ? "M" : s.clip ? "◆" : "•"}
            </b>
          ) : null,
        )}
        {[...new Set([n, i])].map((k) => (
          <div
            key={k}
            className={"cursor " + (k === n ? "fixed" : "")}
            style={{ left: at(k) }}
          >
            {points[k] && (
              <i style={{ top: 50 - 43 * points[k]!.y + "%" }}>
                {points[k]?.mate ? "M" : ""}
              </i>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
