/**
 * Runtime of the browser engine on the same tasks that the Python suite times
 * (vdpm.research.timing). Runs only with VDPM_EXPORT=1 and writes
 * results/verification/timing_typescript.json; otherwise it is skipped so the
 * normal test run stays fast and deterministic.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { cpus, platform, release, arch } from "node:os";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { evaluateCorner, rankSetups, referenceCircuit, corners, type AeroSetup } from "./index";

const ROOT = resolve(__dirname, "../../..");
const EXPORT = process.env.VDPM_EXPORT === "1";
const VEH = { mass: 800, referenceArea: 1.5, friction: 1.5 };
const ENV = { airDensity: 1.225, gravity: 9.81 };
const A: AeroSetup = { name: "Setup A", dragCoefficient: 0.8, downforceCoefficient: 2.5 };

function quantile(sorted: number[], p: number): number {
  // Same "exclusive" method as Python's statistics.quantiles(n=4).
  const n = sorted.length;
  const h = (n + 1) * p;
  const lo = Math.floor(h);
  if (lo < 1) return sorted[0]!;
  if (lo >= n) return sorted[n - 1]!;
  return sorted[lo - 1]! + (h - lo) * (sorted[lo]! - sorted[lo - 1]!);
}

function time(task: string, fn: () => unknown, calls: number, repeats: number) {
  for (let i = 0; i < Math.max(1, Math.floor(calls / 10)); i++) fn();
  const samples: number[] = [];
  for (let r = 0; r < repeats; r++) {
    const start = process.hrtime.bigint();
    for (let i = 0; i < calls; i++) fn();
    samples.push(Number(process.hrtime.bigint() - start) / calls / 1000);
  }
  const s = [...samples].sort((a, b) => a - b);
  return { task, median_us: quantile(s, 0.5), q1_us: quantile(s, 0.25), q3_us: quantile(s, 0.75), repeats, calls_per_repeat: calls };
}

describe.skipIf(!EXPORT)("timing export", () => {
  it("times the engine and writes the result", () => {
    const repeats = 15;
    const results = [time("one setup, one corner (evaluate_corner)", () => evaluateCorner(VEH, A, 30, 60, ENV), 2000, repeats)];
    const circuit = referenceCircuit("C");
    for (const n of [2, 10, 50]) {
      const setups: AeroSetup[] = Array.from({ length: n }, (_, i) => ({
        name: `S${i}`,
        dragCoefficient: 0.7 + (0.5 * i) / Math.max(1, n - 1),
        downforceCoefficient: 2.0 + (2.0 * i) / Math.max(1, n - 1),
      }));
      const calls = Math.max(5, Math.floor(400 / n));
      results.push(
        time(`rank ${n} setups on Circuit C (${corners(circuit).length} corners)`, () => rankSetups(VEH, setups, circuit, undefined, ENV), calls, repeats),
      );
    }
    const out = resolve(ROOT, "results/verification");
    mkdirSync(out, { recursive: true });
    const env = { node: process.version, platform: `${platform()} ${release()}`, arch: arch(), cpu: cpus()[0]?.model ?? "unknown", logical_cpus: cpus().length };
    writeFileSync(resolve(out, "timing_typescript.json"), JSON.stringify({ environment: env, results }, null, 2) + "\n");
    expect(results.every((r) => r.median_us > 0)).toBe(true);
  });
});
