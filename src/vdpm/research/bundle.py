"""Verification bundle for publication (results/verification/).

Writes, from actual runs:

* ``golden_report.json`` / ``.md``: every golden case recomputed by Python and
  compared value by value with the browser engine's output (count, maximum
  absolute and relative difference, worst value, mismatches).
* ``table2_diff.csv``: manuscript Table 2 against the recomputed values.
* ``timing_python.csv``: runtime of the Python engine. The TypeScript runtime
  is written by ``VDPM_EXPORT=1 npx vitest run src/engine/timing.test.ts``.
* ``manifest.json``: git commit, package and tool versions, seed, OS and CPU.

Agreement between two implementations shows that the code computes the
equations as written. It is not physical validation of the model.
"""

from __future__ import annotations

import csv
import json
import math
import os
import platform
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..golden import build_golden_cases
from .crosscircuit import run_manifest, shared_inputs
from .timing import environment_description, run_timings
from .verification import verify_table_2

__all__ = ["compare_values", "write_bundle"]


def _flatten(ref: Any, other: Any, path: str, out: list[tuple[str, Any, Any]]) -> None:
    if isinstance(ref, dict):
        for k, v in ref.items():
            _flatten(v, other.get(k) if isinstance(other, dict) else None, f"{path}.{k}", out)
    elif isinstance(ref, list):
        others = other if isinstance(other, list) else []
        for i, v in enumerate(ref):
            _flatten(v, others[i] if i < len(others) else None, f"{path}[{i}]", out)
    else:
        out.append((path, ref, other))


def _number(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if v == "Infinity":
        return math.inf
    if v == "-Infinity":
        return -math.inf
    return None


def compare_values(reference: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
    """Value-by-value comparison of two golden-format documents."""
    tol = float(reference.get("relative_tolerance", 1e-12))
    pairs: list[tuple[str, Any, Any]] = []
    for section in ("corner_cases", "circuit_cases"):
        _flatten(reference[section], other.get(section), section, pairs)
    numeric = exact = 0
    max_abs = max_rel = 0.0
    worst = ("", 0.0)
    mismatches: list[str] = []
    for path, a, b in pairs:
        x, y = _number(a), _number(b)
        if x is None or y is None:
            exact += 1
            if a != b:
                mismatches.append(path)
            continue
        numeric += 1
        if math.isinf(x) or math.isinf(y):
            if x != y:
                mismatches.append(path)
            continue
        diff = abs(x - y)
        scale = max(abs(x), abs(y))
        rel = diff / scale if scale > 1e-12 else diff
        max_abs = max(max_abs, diff)
        if rel > max_rel:
            max_rel, worst = rel, (path, rel)
        if rel > tol:
            mismatches.append(path)
    return {
        "values_compared": len(pairs),
        "numeric_values": numeric,
        "non_numeric_values": exact,
        "corner_cases": len(reference["corner_cases"]),
        "circuit_cases": len(reference["circuit_cases"]),
        "max_abs_difference": max_abs,
        "max_rel_difference": max_rel,
        "worst_value": worst[0],
        "relative_tolerance": tol,
        "mismatches": len(mismatches),
        "first_mismatches": mismatches[:20],
    }


def _cpu() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def write_bundle(
    out_dir: str | Path,
    browser_output: str | Path,
    seed: int = 20261122,
    samples: int = 5000,
) -> dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # Golden cases: regenerate from the Python engine, compare with the browser engine.
    golden = build_golden_cases()
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "g.json"
        p.write_text(json.dumps(golden, allow_nan=False), encoding="utf-8")
        reference = json.loads(p.read_text(encoding="utf-8"))
    browser = json.loads(Path(browser_output).read_text(encoding="utf-8"))
    report = compare_values(reference, browser)
    report["browser_output"] = str(Path(browser_output).as_posix())
    (out / "golden_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Table 2.
    rows = verify_table_2()
    with (out / "table2_diff.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(
            [
                "setup",
                "quantity",
                "unit",
                "printed",
                "computed",
                "abs_diff",
                "within_printed_resolution",
                "hand_calculation",
                "rel_error_vs_hand",
            ]
        )
        for r in rows:
            w.writerow(
                [
                    r.setup,
                    r.quantity,
                    r.unit,
                    r.printed,
                    repr(r.computed),
                    abs(r.computed - r.printed),
                    r.within_printed_resolution,
                    repr(r.hand),
                    r.relative_error_vs_hand,
                ]
            )

    # Python runtime.
    timings = run_timings()
    with (out / "timing_python.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["task", "median_us", "q1_us", "q3_us", "repeats", "calls_per_repeat"])
        for t in timings:
            w.writerow(
                [
                    t.task,
                    f"{t.median_us:.3f}",
                    f"{t.q1_us:.3f}",
                    f"{t.q3_us:.3f}",
                    t.repeats,
                    t.calls_per_repeat,
                ]
            )
    ts_path = out / "timing_typescript.json"
    ts = json.loads(ts_path.read_text(encoding="utf-8")) if ts_path.exists() else None

    manifest = run_manifest(seed, samples, shared_inputs())
    manifest |= {
        "os": f"{platform.system()} {platform.release()}",
        "cpu": _cpu(),
        "logical_cpus": os.cpu_count(),
        "python_environment": environment_description(),
        "typescript_environment": ts["environment"] if ts else None,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    summary = {
        "golden": report,
        "table2": {
            "values": len(rows),
            "all_within_printed_resolution": all(r.within_printed_resolution for r in rows),
            "max_abs_diff_vs_printed": max(abs(r.computed - r.printed) for r in rows),
            "max_rel_error_vs_hand": max(r.relative_error_vs_hand for r in rows),
        },
        "timing_python": [asdict(t) for t in timings],
        "timing_typescript": ts["results"] if ts else None,
        "manifest": manifest,
    }
    (out / "README.md").write_text(_readme(summary), encoding="utf-8")
    return summary


def _readme(s: dict[str, Any]) -> str:
    g, t2, m = s["golden"], s["table2"], s["manifest"]
    lines = [
        "# Verification bundle",
        "",
        f"Generated by `scripts/verification_bundle.sh` at commit `{m['git_commit']}` "
        f"(vdpm {m['vdpm_version']}). Every number below comes from that run."
        + (
            " **Warning: the code differed from that commit when this bundle was made.**"
            if m.get("code_differs_from_commit")
            else " The code matched that commit exactly."
        ),
        "",
        "Agreement between the Python and TypeScript implementations shows that both compute "
        "the model's equations identically. It is **not** physical validation of the model.",
        "",
        "## Cross-implementation agreement (`golden_report.json`)",
        "",
        f"- Golden cases: {g['corner_cases']} corner evaluations and "
        f"{g['circuit_cases']} rankings.",
        f"- Values compared: {g['values_compared']:,} ({g['numeric_values']:,} numeric, "
        f"{g['non_numeric_values']:,} labels, flags or ranks).",
        f"- Maximum absolute difference: {g['max_abs_difference']:.3e}.",
        f"- Maximum relative difference: {g['max_rel_difference']:.3e} "
        f"(tolerance {g['relative_tolerance']:.0e}).",
        f"- Values outside tolerance: {g['mismatches']}.",
        "",
        "## Table 2 (`table2_diff.csv`)",
        "",
        f"- {t2['values']} values recomputed from Table 1; all within the printed resolution: "
        f"**{'yes' if t2['all_within_printed_resolution'] else 'NO'}**.",
        "- Largest absolute difference from the printed value: "
        f"{t2['max_abs_diff_vs_printed']:.4g}.",
        f"- Largest relative difference from an independent hand calculation: "
        f"{t2['max_rel_error_vs_hand']:.2e}.",
        "",
        "## Runtime",
        "",
        "Median time per call over 15 repeats (interquartile range in brackets).",
        "",
        "| Task | Python (µs) | TypeScript (µs) |",
        "| --- | ---: | ---: |",
    ]
    ts = {r["task"]: r for r in (s["timing_typescript"] or [])}
    for p in s["timing_python"]:
        t = ts.get(p["task"])
        tcell = (
            "not run"
            if t is None
            else (f"{t['median_us']:.1f} [{t['q1_us']:.1f}–{t['q3_us']:.1f}]")
        )
        lines.append(
            f"| {p['task']} | {p['median_us']:.1f} [{p['q1_us']:.1f}–{p['q3_us']:.1f}] | {tcell} |"
        )
    pe, te = m["python_environment"], m["typescript_environment"]
    lines += [
        "",
        f"Python {pe['python']} ({pe['implementation']}); "
        + (f"Node {te['node']}; " if te else "")
        + f"{m['os']}; CPU {m['cpu']} ({m['logical_cpus']} logical).",
        "",
        "## Tests",
        "",
        "- `pytest.txt` and `vitest.txt`: full test output, including the edge cases "
        "(`tests/test_edge_cases.py`, `web/src/engine/edge.test.ts`): every setup fails, exact "
        "ties, a single setup, zero downforce, a margin of exactly zero, the critical-radius "
        "boundary, an empty circuit and invalid inputs.",
        "- `manifest.json`: commit, versions, seed, OS and CPU.",
        "",
    ]
    return "\n".join(lines)
