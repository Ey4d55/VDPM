/**
 * Edge cases of the engine, mirrored one for one in tests/test_edge_cases.py so
 * that both implementations are held to the same behaviour.
 */
import { describe, expect, it } from "vitest";
import { best, criticalRadius, downforceFactor, evaluateCorner, rankSetups, type Circuit } from "./index";

const VEH = { mass: 800, referenceArea: 1.5, friction: 1.5 };
const ENV = { airDensity: 1.225, gravity: 9.81 };
const A = { name: "Setup A", dragCoefficient: 0.8, downforceCoefficient: 2.5 };
const B = { name: "Setup B", dragCoefficient: 1.1, downforceCoefficient: 3.5 };

const circuit = (corners: [number, number][], straight = true): Circuit => ({
  name: "Test",
  segments: corners.flatMap(([r, v], i) => [
    { kind: "corner" as const, length: 100, speed: v, radius: r, name: `T${i + 1}` },
    ...(straight ? [{ kind: "straight" as const, length: 300, speed: 60, radius: null, name: `S${i + 1}` }] : []),
  ]),
});

describe("edge cases", () => {
  it("every setup fails: nothing is eligible and nothing is recommended", () => {
    const c = circuit([[20, 40]]); // 80 m/s^2 demand, far above the available grip
    const r = rankSetups(VEH, [A, B], c, undefined, ENV);
    expect(r.entries.every((e) => !e.eligible && e.score === null && e.rank === null)).toBe(true);
    expect(best(r)).toBeNull();
    const ungated = rankSetups(VEH, [A, B], c, undefined, ENV, "ratio", "none");
    expect(ungated.entries.every((e) => e.score !== null)).toBe(true);
  });

  it("exact ties share the rank", () => {
    const r = rankSetups(VEH, [A, { ...A, name: "Setup A copy" }], circuit([[60, 30]]), undefined, ENV);
    expect(r.entries.map((e) => e.rank)).toEqual([1, 1]);
    expect(r.entries[0]!.score).toBe(0);
    expect(r.entries[1]!.score).toBe(0);
  });

  it("a single setup ranks first with zero penalties", () => {
    const r = rankSetups(VEH, [B], circuit([[60, 30]]), undefined, ENV);
    const e = r.entries[0]!;
    expect([e.rank, e.score, e.dragPenalty, e.gripPenalty, e.marginPenalty]).toEqual([1, 0, 0, 0, 0]);
  });

  it("zero downforce: grip is mu m g and the critical radius is infinite", () => {
    const c = evaluateCorner(VEH, { name: "Flat", dragCoefficient: 0.8, downforceCoefficient: 0 }, 30, 60, ENV);
    expect(c.downforce).toBe(0);
    expect(c.availableGrip).toBe(1.5 * 800 * 9.81);
    expect(c.criticalRadius).toBe(Infinity);
    expect(c.gripLimited).toBe(true);
  });

  it("a margin of exactly zero is feasible", () => {
    // m v^2 / r = 1000 * 10^2 / 10 = 10 000 N = mu m g with mu = 1, g = 10, no downforce.
    const c = evaluateCorner(
      { mass: 1000, referenceArea: 1, friction: 1 },
      { name: "Flat", dragCoefficient: 1, downforceCoefficient: 0 },
      10,
      10,
      { airDensity: 1, gravity: 10 },
    );
    expect(c.requiredForce).toBe(10000);
    expect(c.availableGrip).toBe(10000);
    expect(c.margin).toBe(0);
    expect(c.feasible).toBe(true);
    const r = rankSetups(
      { mass: 1000, referenceArea: 1, friction: 1 },
      [{ name: "Flat", dragCoefficient: 1, downforceCoefficient: 0 }],
      circuit([[10, 10]]),
      undefined,
      { airDensity: 1, gravity: 10 },
    );
    expect(r.entries[0]!.eligible).toBe(true);
  });

  it("r* boundary: grip limited below r*, not at or above it", () => {
    // k = 0.5 * rho * C_DF * A = 1, so r* = m / (mu k) = 1000 m exactly.
    const veh = { mass: 1000, referenceArea: 2, friction: 1 };
    const env = { airDensity: 1, gravity: 10 };
    const s = { name: "S", dragCoefficient: 1, downforceCoefficient: 1 };
    expect(downforceFactor(1, 1, 2)).toBe(1);
    expect(criticalRadius(1000, 1, 1)).toBe(1000);
    const at = evaluateCorner(veh, s, 50, 1000, env);
    expect(at.criticalRadius).toBe(1000);
    expect(at.gripLimited).toBe(false);
    expect(at.maxCorneringSpeed).toBe(Infinity);
    const below = evaluateCorner(veh, s, 50, 999, env);
    expect(below.gripLimited).toBe(true);
    expect(Number.isFinite(below.maxCorneringSpeed)).toBe(true);
  });

  it("an empty circuit, or one with no corner, is rejected", () => {
    expect(() => rankSetups(VEH, [A], { name: "Empty", segments: [] }, undefined, ENV)).toThrow(/at least one segment/);
    const straightOnly: Circuit = { name: "Drag strip", segments: [{ kind: "straight", length: 400, speed: 60, radius: null, name: "S1" }] };
    expect(() => rankSetups(VEH, [A], straightOnly, undefined, ENV)).toThrow(/at least one corner/);
  });

  it("invalid inputs are rejected", () => {
    const c = circuit([[60, 30]]);
    expect(() => rankSetups({ ...VEH, mass: -1 }, [A], c, undefined, ENV)).toThrow(RangeError);
    expect(() => rankSetups({ ...VEH, referenceArea: 0 }, [A], c, undefined, ENV)).toThrow(RangeError);
    expect(() => rankSetups(VEH, [A], c, undefined, { ...ENV, airDensity: Number.NaN })).toThrow(RangeError);
    expect(() => rankSetups(VEH, [{ ...A, dragCoefficient: -0.1 }], c, undefined, ENV)).toThrow(RangeError);
    expect(() => rankSetups(VEH, [{ ...A, downforceCoefficient: -1 }], c, undefined, ENV)).toThrow(RangeError);
    expect(() => rankSetups(VEH, [A], circuit([[-5, 30]]), undefined, ENV)).toThrow(RangeError);
    expect(() => rankSetups(VEH, [A], circuit([[60, 0]]), undefined, ENV)).toThrow(RangeError);
    expect(() => rankSetups(VEH, [], c, undefined, ENV)).toThrow(/at least one setup/);
    expect(() => rankSetups(VEH, [A, A], c, undefined, ENV)).toThrow(/unique/);
    expect(() => rankSetups(VEH, [A], c, { drag: 0.5, grip: 0.5, margin: 0.5 }, ENV)).toThrow(RangeError);
    expect(() => evaluateCorner(VEH, A, Number.POSITIVE_INFINITY, 60, ENV)).toThrow(RangeError);
  });
});
