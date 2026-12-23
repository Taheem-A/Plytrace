import { describe, it, expect } from "vitest";
import { Chess } from "chess.js";
import { squares } from "./Board";
import { impact } from "./Studio";
import { clock, pct, score, type Line, type Score } from "./data";
describe("studio", () => {
  it("rotates files, ranks and pieces", () => {
    const f = new Chess().fen();
    expect(squares(f, "black")[0]).toEqual({ sq: "h1", code: "R" });
    expect(squares(f, "white")[0]).toEqual({ sq: "a8", code: "r" });
  });
  it("keeps graph in white POV", () => {
    const l = { cp: -40, whiteCP: 40 } as Line;
    expect(score(l, true)).toBe("+0.40");
    expect(score(l)).toBe("-0.40");
  });
  it("retains mate signs and missing data", () => {
    const l = { mate: -2, whiteMate: 2 } as Line;
    expect(score(l)).toBe("−M2");
    expect(score(l, true)).toBe("+M2");
    expect(pct(null)).toBe("—");
    expect(clock(null)).toBe("—");
    expect(clock(60)).toBe("1:00");
  });
  it("surfaces mate even in saturated positions", () => {
    expect(
      impact({ loss: 0, tags: ["Lost forced mate"] } as Score),
    ).toBeGreaterThan(0.25);
    expect(impact()).toBe(0);
  });
});
