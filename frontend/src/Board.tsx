import { useState } from "react";
import type { Side } from "./data";
const shapes: Record<string, string> = {
  p: "M13 39v-3q0-5 7-9l1-3a8 8 0 1 1 8 0l1 3q7 4 7 9v3Z",
  r: "M12 39v-4l4-4V20l-5-4V7h7v6h4V7h6v6h4V7h7v9l-5 4v11l4 4v4Z",
  n: "M10 39q1-7 10-12 7-4 7-10l-5 5-6 2-5 5q-6 0-5-6l6-10 6-3 1-6 6 5 5-4-1 5q13 6 11 29Z",
  b: "M11 39q0-4 9-7l-2-4q-10-7 4-17a4 4 0 1 1 6 0q14 10 4 17l-2 4q9 3 9 7Z",
  q: "M13 39v-4l3-3-7-17 10 8-2-12 6 10 2-13 2 13 6-10-2 12 10-8-7 17 3 3v4Z",
  k: "M13 39v-4l3-3Q3 15 14 14q5-1 9 6l-2-7h8l-2 7q4-7 9-6 11 1-2 18l3 3v4Z",
};
const lines: Record<string, string> = {
  p: "M17 31Q25 28 33 31",
  r: "M16 20H34M16 31H34",
  n: "M14 16l3-1M10 24l1-1M29 14q8 5 6 19",
  b: "M23 22l6-8M18 28h14M19 32h12",
  q: "M16 30q9-4 18 0M16 33h18",
  k: "M16 30Q25 26 34 30M16 33h18M25 21v5",
};
export function Piece({ code }: { code: string }) {
  const t = code.toLowerCase(),
    black = t === code,
    edge = "#18252b",
    fill = black ? "#21323a" : "#fffaf0",
    detail = black ? "#c8d3d0" : edge;
  return (
    <svg className="piece" viewBox="0 0 50 50" aria-hidden="true">
      <g
        fill={fill}
        stroke={edge}
        strokeWidth="2.05"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        {t === "k" && <path d="M25 4v10M20 8h10" strokeWidth="3" />}
        <path d={shapes[t]} />
        {t === "q" &&
          [
            [9, 14],
            [17, 10],
            [25, 7],
            [33, 10],
            [41, 14],
          ].map(([x, y]) => <circle key={x} cx={x} cy={y} r="2.25" />)}
        <path d={lines[t]} fill="none" stroke={detail} strokeWidth="1.65" />
        <path d={t === "p" ? "M14 38h22l3 5H11Z" : "M11 38h28l3 6H8Z"} />
        {black && (
          <path
            d={t === "p" ? "M15 38h20" : "M12 38h26"}
            stroke={detail}
            strokeWidth="1.2"
          />
        )}
      </g>
    </svg>
  );
}
export function squares(fen: string, side: Side) {
  const pieces = fen
    .split(" ")[0]
    .replace(/[1-8]/g, (n) => " ".repeat(Number(n)))
    .replaceAll("/", "");
  const list = Array.from(pieces, (code, i) => ({
    code,
    sq: "abcdefgh"[i % 8] + (8 - Math.floor(i / 8)),
  }));
  return side === "black" ? list.reverse() : list;
}
export const names: Record<string, string> = {
  p: "pawn",
  k: "king",
  q: "queen",
  n: "knight",
  b: "bishop",
  r: "rook",
};
type Props = {
  fen: string;
  side: Side;
  highlight?: string;
  arrows?: string[];
  legal?: string[];
  choose?: (s: string) => void;
  mini?: boolean;
};
export function Board({
  fen,
  side,
  highlight,
  arrows = [],
  legal,
  choose,
  mini,
}: Props) {
  const cells = squares(fen, side);
  const [from, set] = useState(""),
    [promotion, promote] = useState<string[]>([]);
  function click(sq: string) {
    const moves = legal?.filter((m) => from && m.startsWith(from + sq)) || [];
    if (moves.length > 1) promote(moves);
    else if (moves.length === 1) choose?.(moves[0]);
    set(from !== sq && legal?.some((m) => m.startsWith(sq)) ? sq : "");
  }
  function xy(sq: string) {
    const i = cells.findIndex((c) => c.sq === sq);
    return [(i % 8) + 0.5, Math.floor(i / 8) + 0.5];
  }
  return (
    <div
      className={"board" + (mini ? " mini" : "")}
      role="group"
      aria-label={side + " orientation chessboard"}
    >
      {cells.map(({ sq, code }, i) => {
        const target = from && legal?.some((m) => m.startsWith(from + sq)),
          cls =
            "square " +
            ((i + Math.floor(i / 8)) % 2 ? "slate" : "cream") +
            (highlight?.includes(sq) ? " lit" : "") +
            (sq === from ? " selected" : "") +
            (target ? " target" : "");
        const content = (
          <>
            {code !== " " && <Piece code={code} />}
            {!mini && i % 8 === 0 && <small>{sq[1]}</small>}
            {!mini && i >= 56 && <small>{sq[0]}</small>}
          </>
        );
        const title =
          sq +
          (code === " "
            ? ""
            : (code === code.toLowerCase() ? " black " : " white ") +
              names[code.toLowerCase()]);
        return choose ? (
          <button
            className={cls}
            key={sq}
            onClick={() => click(sq)}
            aria-label={title}
          >
            {content}
          </button>
        ) : (
          <div className={cls} key={sq} title={title}>
            {content}
          </div>
        );
      })}
      {arrows.length > 0 && (
        <svg className="arrows" viewBox="0 0 8 8">
          {arrows.map((u, i) => {
            const [x, y] = xy(u.slice(0, 2)),
              [a, b] = xy(u.slice(2, 4)),
              d = Math.hypot(a - x, b - y);
            return (
              <path
                key={i}
                transform={
                  "translate(" +
                  x +
                  " " +
                  y +
                  ") rotate(" +
                  (Math.atan2(b - y, a - x) * 180) / Math.PI +
                  ")"
                }
                d={
                  "M0 -.085H" +
                  (d - 0.42) +
                  "v-.13L" +
                  (d - 0.045) +
                  " 0 " +
                  (d - 0.42) +
                  " .215v-.13H0Z"
                }
                fill={i ? "#cf672c" : "#008473"}
                opacity=".88"
              />
            );
          })}
        </svg>
      )}
      {promotion.length > 0 && (
        <div className="promotion card">
          <b>Promote to</b>
          {promotion.map((m) => (
            <button
              key={m}
              onClick={() => {
                choose?.(m);
                promote([]);
              }}
            >
              {names[m[4]]}
            </button>
          ))}
          <button onClick={() => promote([])}>Cancel</button>
        </div>
      )}
    </div>
  );
}
