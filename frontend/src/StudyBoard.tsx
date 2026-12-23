import { useId, useLayoutEffect, useRef, useState, useMemo } from "react";
import { Chess } from "chess.js";
import { names, Piece, squares } from "./Board";
import type { Ply, Side } from "./data";

export type Evidence = {
  kind: string;
  arrows: string[];
  targets: string[];
  reason: string;
};
export type Frame = Ply & {
  root: string;
  line: string;
  index: number;
  preview: Evidence;
  observed?: Evidence;
};
type Props = {
  fen: string;
  side: Side;
  last?: Ply;
  position: string;
  choose: (u: string) => void;
  evidence?: Evidence;
  pen: boolean;
  clear: number;
  terminal: boolean;
};
type Arrow = { from: string; to: string; horizontal?: boolean };
type Gesture = Arrow & {
  id: number;
  x: number;
  y: number;
  right: boolean;
  moving: boolean;
  dx: number;
  dy: number;
};

export function pathsFor(last: Ply) {
  const a = last.uci.slice(0, 2),
    b = last.uci.slice(2, 4),
    paths = [[a, b]];
  if (last.san.startsWith("O-O"))
    paths.push([
      (b[0] === "g" ? "h" : "a") + a[1],
      (b[0] === "g" ? "f" : "d") + a[1],
    ]);
  return paths;
}
export function StudyBoard(props: Props) {
  const box = useRef<HTMLDivElement>(null),
    prior = useRef<Props>(props),
    time = useRef(0);
  useLayoutEffect(() => {
    const old = prior.current;
    prior.current = props;
    if (old.fen === props.fen && old.side === props.side) return;
    const now = performance.now(),
      fast = now - time.current < 95;
    time.current = now;
    if (
      fast ||
      old.side !== props.side ||
      matchMedia("(prefers-reduced-motion: reduce)").matches
    )
      return;
    const forward =
      props.last?.pre === old.fen && props.last.post === props.fen;
    const step = forward
      ? props.last
      : old.last?.pre === props.fen && old.last.post === old.fen
        ? old.last
        : undefined;
    if (!step) return;
    const square = (s: string) =>
      box.current!.querySelector<HTMLElement>('[data-square="' + s + '"]')!;
    for (const pair of pathsFor(step)) {
      const [a, b] = forward ? pair : pair.reverse(),
        from = square(a).getBoundingClientRect(),
        to = square(b).getBoundingClientRect();
      const piece = square(b).querySelector<SVGElement>(".piece");
      piece?.animate(
        [
          {
            transform:
              "translate(" +
              (from.left - to.left) +
              "px," +
              (from.top - to.top) +
              "px)",
            zIndex: 4,
          },
          { transform: "translate(0,0)", zIndex: 4 },
        ],
        { duration: 150, easing: "ease-out" },
      );
    }
  });
  return (
    <div ref={box}>
      <Surface key={props.position + "@" + props.clear} {...props} />
    </div>
  );
}
function Surface({ fen, side, choose, last, evidence, pen, terminal }: Props) {
  const cells = squares(fen, side),
    id = useId();
  const [from, select] = useState(""),
    [promotion, promote] = useState<string[]>([]),
    [arrows, draw] = useState<Arrow[]>([]),
    [marks, mark] = useState<string[]>([]),
    [gesture, track] = useState<Gesture>(),
    [start, begin] = useState("");
  const legal = useMemo(
    () =>
      terminal ? [] : new Chess(fen).moves({ verbose: true }).map((m) => m.lan),
    [fen, terminal],
  );
  function coord(s: string) {
    const n = cells.findIndex((c) => c.sq === s);
    return [(n % 8) + 0.5, Math.floor(n / 8) + 0.5];
  }
  function hit(e: React.PointerEvent) {
    const r = e.currentTarget.getBoundingClientRect(),
      x = Math.floor((8 * (e.clientX - r.left)) / r.width),
      y = Math.floor((8 * (e.clientY - r.top)) / r.height);
    return x < 0 || x > 7 || y < 0 || y > 7 ? "" : cells[y * 8 + x].sq;
  }
  function toggle(a: Arrow) {
    if (a.from === a.to) {
      mark((m) =>
        m.includes(a.to) ? m.filter((x) => x !== a.to) : [...m, a.to],
      );
      return;
    }
    draw((all) => {
      const rest = all.filter(
        (b) =>
          !(
            (a.from === b.from && a.to === b.to) ||
            (a.to === b.from && a.from === b.to)
          ),
      );
      return rest.length === all.length ? [...all, a] : rest;
    });
  }
  function clear() {
    draw([]);
    mark([]);
    begin("");
  }
  function primary(a: string, b: string) {
    clear();
    const options = legal.filter((u) => a && u.startsWith(a + b));
    if (options.length > 1) promote(options);
    else if (options.length) choose(options[0]);
    select(
      !options.length && a !== b && legal.some((u) => u.startsWith(b)) ? b : "",
    );
  }
  function tap(s: string) {
    if (pen) {
      if (start) toggle({ from: start, to: s });
      begin(start ? "" : s);
      select("");
    } else primary(from, s);
  }
  function arrow(a: Arrow, engine = false, alternative = false) {
    const [x, y] = coord(a.from),
      [u, v] = coord(a.to),
      knight = !engine && Math.abs((x - u) * (y - v)) === 2;
    const h = a.horizontal ?? true,
      dx = knight && h ? 0 : u - x,
      dy = knight && !h ? 0 : v - y,
      len = Math.hypot(dx, dy);
    if (!len) return null;
    const path =
      "M" +
      x +
      " " +
      y +
      (knight ? " L" + (h ? u : x) + " " + (h ? y : v) : "") +
      " L" +
      (u - (0.26 * dx) / len) +
      " " +
      (v - (0.26 * dy) / len);
    return (
      <path
        key={(engine ? "proof" : "manual") + a.from + a.to}
        data-path={a.from + a.to}
        d={path}
        className={alternative ? "alternative" : engine ? "proof" : "manual"}
        stroke="currentColor"
        strokeWidth=".13"
        strokeLinejoin="round"
        strokeLinecap="round"
        fill="none"
        markerEnd={
          "url(#" + id + (alternative ? "a" : engine ? "e" : "m") + ")"
        }
      />
    );
  }
  const moving =
    gesture?.moving &&
    !gesture.right &&
    legal.some((u) => u.startsWith(gesture.from));
  const ghost =
    evidence?.kind === "next move" || evidence?.kind === "comparison";
  return (
    <div
      className="board interactive"
      aria-label={side + " orientation chessboard"}
      role="group"
      onContextMenu={(e) => e.preventDefault()}
      onPointerDown={(e) => {
        if (gesture || promotion.length || ![0, 2].includes(e.button)) return;
        const sq = hit(e);
        if (!sq) return;
        if (!e.button && !pen) clear();
        e.currentTarget.setPointerCapture(e.pointerId);
        track({
          from: sq,
          to: sq,
          x: e.clientX,
          y: e.clientY,
          id: e.pointerId,
          right: e.button === 2,
          moving: false,
          dx: 0,
          dy: 0,
        });
      }}
      onPointerMove={(e) => {
        if (gesture?.id !== e.pointerId) return;
        const dx = e.clientX - gesture.x,
          dy = e.clientY - gesture.y;
        if (!gesture.moving && Math.hypot(dx, dy) < 5) return;
        if (
          !gesture.moving &&
          !gesture.right &&
          legal.some((m) => m.startsWith(gesture.from))
        )
          clear();
        track({
          ...gesture,
          to: hit(e),
          moving: true,
          dx,
          dy,
          horizontal: gesture.horizontal ?? Math.abs(dx) >= Math.abs(dy),
        });
      }}
      onPointerCancel={(e) => {
        if (gesture?.id === e.pointerId) track(undefined);
      }}
      onLostPointerCapture={() => track(undefined)}
      onPointerUp={(e) => {
        if (gesture?.id !== e.pointerId) return;
        track(undefined);
        const to = hit(e);
        if (!to) return;
        if (gesture.right) toggle({ ...gesture, to });
        else if (gesture.from === to) tap(to);
        else if (pen && !moving) toggle({ ...gesture, to });
        else primary(gesture.from, to);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          if (gesture || promotion.length || from || start) e.stopPropagation();
          track(undefined);
          promote([]);
          select("");
          begin("");
        }
      }}
    >
      {cells.map(({ sq, code }, i) => {
        const source = moving ? gesture?.from : pen ? start : from,
          dragging = moving && gesture?.from === sq;
        return (
          <button
            data-square={sq}
            title={sq}
            key={sq}
            className={[
              "square",
              (i + Math.floor(i / 8)) % 2 ? "slate" : "cream",
              last?.uci.includes(sq) ? "lit" : "",
              source === sq ? "selected" : "",
              source &&
              (!pen || moving) &&
              legal.some((m) => m.startsWith(source + sq))
                ? "target"
                : "",
              marks.includes(sq) ? "paint" : "",
            ].join(" ")}
            style={dragging ? { zIndex: 5 } : undefined}
            aria-label={
              sq +
              (code === " "
                ? " empty"
                : (code === code.toUpperCase() ? " white " : " black ") +
                  names[code.toLowerCase()])
            }
            onClick={(e) => {
              if (!e.detail && !promotion.length) tap(sq);
            }}
          >
            {code !== " " &&
              (dragging ? (
                <span
                  className="held"
                  style={{
                    transform:
                      "translate(" + gesture.dx + "px," + gesture.dy + "px)",
                  }}
                >
                  <Piece code={code} />
                </span>
              ) : (
                <Piece code={code} />
              ))}
            {i % 8 === 0 && <small>{sq[1]}</small>}
            {i >= 56 && <small>{sq[0]}</small>}
          </button>
        );
      })}
      {(arrows.length > 0 || gesture?.right || evidence) && (
        <svg
          className={
            "arrows " +
            (ghost ? "ghost" : evidence?.kind === "defense" ? "defense" : "")
          }
          viewBox="0 0 8 8"
          aria-hidden="true"
        >
          <defs>
            {["e", "m", "a"].map((k) => (
              <marker
                key={k}
                id={id + k}
                className={
                  k === "a" ? "alternative" : k === "e" ? "proof" : "manual"
                }
                markerWidth="4"
                markerHeight="4"
                refX="2.4"
                refY="2"
                orient="auto"
              >
                <path fill="currentColor" d="M0 0L4 2L0 4Z" />
              </marker>
            ))}
          </defs>
          {evidence?.targets.map((t) => {
            const [x, y] = coord(t);
            return (
              <rect
                key={t}
                className="proof"
                x={x - 0.44}
                y={y - 0.44}
                width=".88"
                height=".88"
                rx=".1"
                fill="none"
                stroke="currentColor"
                strokeWidth=".085"
              />
            );
          })}
          {evidence?.arrows.map((u, j) =>
            arrow(
              { from: u.slice(0, 2), to: u.slice(2, 4) },
              true,
              j === 1 && evidence.kind === "comparison",
            ),
          )}
          {arrows.map((a) => arrow(a))}
          {gesture?.right && gesture.to && (
            <g opacity=".55">{arrow(gesture)}</g>
          )}
        </svg>
      )}
      {promotion.length > 0 && (
        <div className="promotion card">
          <b>Promote to</b>
          {promotion.map((u) => (
            <button
              key={u}
              onClick={() => {
                promote([]);
                choose(u);
              }}
            >
              {names[u[4]]}
            </button>
          ))}
          <button onClick={() => promote([])}>Cancel</button>
        </div>
      )}
    </div>
  );
}
