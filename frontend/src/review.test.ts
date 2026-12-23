import { it, expect } from "vitest";
import { curves, samples, scale, value } from "./Trajectory";
import { tier } from "./Inspector";
import { pathsFor } from "./StudyBoard";
import type { Detail, Line, Ply } from "./data";

it("distinguishes small advantages and typed scores symmetrically", () => {
  expect(scale(50)).toBeGreaterThan(0.24);
  expect(scale(-50)).toBe(-scale(50));
  expect(value({ whiteCP: -47 } as Line)?.text).toBe("Black −0.47");
  expect(value({ whiteCP: 0 } as Line)?.text).toBe("Equal 0.00");
  expect(value({ whiteCP: 5000 } as Line)).toEqual({
    clip: true,
    text: "White +50.00",
    y: 1,
  });
  expect(value({ whiteMate: -3 } as Line)).toEqual({
    mate: true,
    text: "Black −M3",
    y: -1,
  });
  expect(value({ whiteCP: 53, bound: true } as Line)).toBeUndefined();
  expect(
    value(undefined, { side: "white", terminal: "CHECKMATE" } as Ply)?.text,
  ).toBe("White mates");
  expect(value(undefined, { terminal: "STALEMATE" } as Ply)?.text).toContain(
    "Draw",
  );
});
it("snaps to start and after-ply samples with gaps and no overshooting controls", () => {
  const p = samples({
    plies: [{}, {}, {}, {}, {}],
    scores: {
      0: { best: { whiteCP: 35 }, played: { whiteCP: -50 }, loss: 0.02 },
      1: { played: { whiteCP: 100 }, loss: null },
      3: { played: { whiteCP: 250 }, loss: 0 },
      4: { played: { whiteCP: -20 }, loss: 0.3 },
    },
  } as unknown as Detail);
  expect(p.map((v) => v?.text)).toEqual([
    "White +0.35",
    "Black −0.50",
    undefined,
    undefined,
    "White +2.50",
    "Black −0.20",
  ]);
  const runs = curves(p);
  expect(runs.map((r) => [r.first, r.last])).toEqual([
    [0, 200],
    [800, 1000],
  ]);
  for (const r of runs) {
    const [x0, y0, x1, y1, x2, y2, x3, y3] = r.path
      .replace(/[MC]/g, "")
      .split(" ")
      .map(Number);
    expect(x0).toBeLessThan(x1);
    expect(x1).toBe(x2);
    expect(x2).toBeLessThan(x3);
    expect(y0).toBe(y1);
    expect(y2).toBe(y3);
    for (let i = 0; i <= 100; i++) {
      const t = i / 100,
        y =
          y0 * (1 - t) ** 3 +
          3 * y1 * t * (1 - t) ** 2 +
          3 * y2 * t * t * (1 - t) +
          y3 * t ** 3;
      expect(y).toBeGreaterThanOrEqual(Math.min(y0, y3));
      expect(y).toBeLessThanOrEqual(Math.max(y0, y3));
    }
  }
});
it("uses a minimum of five scores per tier", () => {
  expect(tier(100, 4)).toBe("Insufficient evidence");
  expect(tier(null, 5)).toBe("Insufficient evidence");
  expect(tier(95, 5)).toBe("Good");
});
it("slides both castle pieces and uses the real landing for special moves", () => {
  const paths = (uci: string, san: string) => pathsFor({ uci, san } as Ply);
  expect(paths("e1g1", "O-O")).toEqual([
    ["e1", "g1"],
    ["h1", "f1"],
  ]);
  expect(paths("e8c8", "O-O-O+")).toEqual([
    ["e8", "c8"],
    ["a8", "d8"],
  ]);
  expect(paths("a7a8n", "a8=N")).toEqual([["a7", "a8"]]);
  expect(paths("e5d6", "exd6")).toEqual([["e5", "d6"]]);
});
