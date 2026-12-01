#!/usr/bin/env python3
"""Jump Street: movement trace CSVs -> metrics table + PASS/FAIL against a spec. Stdlib only, Python 3.11+.

  analyze_arcs.py TRACE.csv [TRACE.csv ...] [--spec spec.json] [--plot out.png] [--json out.json]

TRACE.csv columns: t,x,y,vx,vy,grounded (what MovementProbe writes to Logs/harness/scenario/<run>/<name>.csv).
Metrics (same algorithm as MovementMetrics.cs; a missing metric is shown as -):
  apex_h     height gained from the last grounded sample to the apex of the first jump (vy > 0.5 on leaving ground)
  t_apex     seconds from that launch to the apex (vy crosses 0, linear interpolation)
  hang       seconds spent above 90% of apex_h
  accel_t95  seconds from the first movement to 95% of the top |vx|
  stop_dist  distance covered from the end of the top-speed plateau until |vx| <= 0.01
  fps        1/median(dt) of the trace; for fixed-step traces this is the physics rate. A "<n>fps" in the file name
             (e.g. tap_144fps.csv) is shown as the render rate instead.
spec.json: {"apex_h": {"target": 3, "tol_pct": 5}, "t_apex": {"min": 0.3, "max": 0.5}, "max_spread_pct": 2}
  per metric: target + tol_pct | tol_abs, or min / max. A metric is checked in every trace that measured it; a spec'd
  metric that NO trace measured fails. max_spread_pct applies to every metric measured in 2+ traces, so give it the
  same scenario at each frame rate (e.g. hold_jump_30fps.csv hold_jump_60fps.csv hold_jump_144fps.csv).
Exit 0 all checks pass (or no spec), 1 a check failed, 3 usage / unreadable input.
Last line: RESULT: OK <n> checks | RESULT: FAIL <failed>/<n> checks | RESULT: OK metrics only
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

NAN = float("nan")
METRICS = ("apex_h", "t_apex", "hang", "accel_t95", "stop_dist")
LAUNCH_SPEED = 0.5
REST_SPEED = 0.01
HANG_FRACTION = 0.9


def read_trace(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        need = {"t", "x", "y", "vx", "vy", "grounded"}
        if rd.fieldnames is None or not need <= set(rd.fieldnames):
            raise ValueError(f"{path}: need columns {sorted(need)}, got {rd.fieldnames}")
        rows = [{"t": float(r["t"]), "x": float(r["x"]), "y": float(r["y"]), "vx": float(r["vx"]),
                 "vy": float(r["vy"]), "g": float(r["grounded"]) >= 0.5} for r in rd]
    if len(rows) < 3:
        raise ValueError(f"{path}: fewer than 3 samples")
    return rows


def _cross(a: dict, b: dict, level: float) -> float:
    d = b["y"] - a["y"]
    return b["t"] if abs(d) < 1e-9 else a["t"] + (b["t"] - a["t"]) * (level - a["y"]) / d


def jump_metrics(s: list[dict]) -> dict:
    out = {"apex_h": NAN, "t_apex": NAN, "hang": NAN}
    n = len(s)
    i = next((k for k in range(1, n) if s[k - 1]["g"] and not s[k]["g"] and s[k]["vy"] > LAUNCH_SPEED), -1)
    if i < 0:
        return out
    y0, t0 = s[i - 1]["y"], s[i - 1]["t"]
    j = next((k for k in range(i + 1, n) if s[k]["vy"] <= 0.0), -1)
    if j < 0:
        return out
    a, b = s[j - 1], s[j]
    tau = (b["t"] - a["t"]) * a["vy"] / (a["vy"] - b["vy"])
    out["apex_h"] = a["y"] + a["vy"] * tau * 0.5 - y0
    out["t_apex"] = a["t"] + tau - t0
    if out["apex_h"] <= 0:
        return out
    level = y0 + HANG_FRACTION * out["apex_h"]
    t_up = next((_cross(s[k - 1], s[k], level) for k in range(i, j) if s[k]["y"] >= level), NAN)
    t_down = next((_cross(s[k - 1], s[k], level) for k in range(j, n) if s[k]["y"] < level), NAN)
    if not (math.isnan(t_up) or math.isnan(t_down)):
        out["hang"] = t_down - t_up
    return out


def run_metrics(s: list[dict]) -> dict:
    out = {"accel_t95": NAN, "stop_dist": NAN}
    n = len(s)
    sp = [abs(r["vx"]) for r in s]
    smax = max(sp)
    if smax < 0.1:
        return out
    a = next((k for k in range(n) if sp[k] > REST_SPEED), -1)
    if a < 1:
        return out
    t_start = s[a - 1]["t"]
    level = 0.95 * smax
    for k in range(a, n):
        if sp[k] >= level:
            d = sp[k] - sp[k - 1]
            tc = s[k]["t"] if d < 1e-9 else s[k - 1]["t"] + (s[k]["t"] - s[k - 1]["t"]) * (level - sp[k - 1]) / d
            out["accel_t95"] = tc - t_start
            break
    plateau = 0.999 * smax
    p = next((k for k in range(n) if sp[k] >= plateau), -1)
    if p < 0:
        return out
    q = p
    while q + 1 < n and sp[q + 1] >= plateau:
        q += 1
    for k in range(q + 1, n):
        if sp[k] <= REST_SPEED:
            out["stop_dist"] = abs(s[k]["x"] - s[q]["x"])
            break
    return out


def analyze(path: Path) -> dict:
    s = read_trace(path)
    m = {**jump_metrics(s), **run_metrics(s)}
    dts = [s[k]["t"] - s[k - 1]["t"] for k in range(1, len(s)) if s[k]["t"] > s[k - 1]["t"]]
    fps = 1.0 / statistics.median(dts) if dts else NAN
    hint = re.search(r"(\d+(?:\.\d+)?)\s*fps", path.name, re.I)
    m["fps"] = float(hint.group(1)) if hint else fps
    return m


def check_metric(name: str, value: float, rule: dict) -> tuple[bool, str]:
    if math.isnan(value):
        return False, "not measured"
    if "target" in rule:
        tgt = float(rule["target"])
        tol = abs(tgt) * float(rule["tol_pct"]) / 100.0 if "tol_pct" in rule else float(rule.get("tol_abs", 0.0))
        return abs(value - tgt) <= tol + 1e-9, f"{tgt:.4g} +-{tol:.3g}"
    lo, hi = rule.get("min"), rule.get("max")
    ok = (lo is None or value >= float(lo)) and (hi is None or value <= float(hi))
    return ok, f"[{'-inf' if lo is None else lo}, {'inf' if hi is None else hi}]"


def spread_pct(values: list[float]) -> float:
    mean = sum(values) / len(values)
    return (max(values) - min(values)) / abs(mean) * 100.0 if mean else (0.0 if max(values) == min(values) else math.inf)


def fmt(v: float) -> str:
    return "-" if isinstance(v, float) and math.isnan(v) else f"{v:.4f}"


def plot(paths: list[Path], out: str) -> str:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return "plot skipped: matplotlib is not installed"
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    for p in paths:
        s = read_trace(p)
        ax1.plot([r["t"] for r in s], [r["y"] for r in s], label=p.stem)
        ax2.plot([r["t"] for r in s], [r["vx"] for r in s], label=p.stem)
    ax1.set_ylabel("y"); ax2.set_ylabel("vx"); ax2.set_xlabel("t (s)")
    ax1.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(out, dpi=110); plt.close(fig)
    return f"plot written: {out}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("traces", nargs="+")
    ap.add_argument("--spec")
    ap.add_argument("--plot", metavar="PNG")
    ap.add_argument("--json", metavar="OUT")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    paths = [Path(t) for t in a.traces]
    try:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8")) if a.spec else {}
        results = {p.name: analyze(p) for p in paths}
    except (OSError, ValueError, KeyError) as e:
        print(f"analyze_arcs.py: {e}", file=sys.stderr)
        return 3

    cols = ("fps",) + METRICS
    namew = max(len(n) for n in results)
    print(f"{'trace':<{namew}}  " + "  ".join(f"{c:>9}" for c in cols))
    for n, m in results.items():
        print(f"{n:<{namew}}  " + "  ".join(f"{fmt(m[c]):>9}" for c in cols))

    rows: list[tuple[str, str, str, bool]] = []
    for k in METRICS:
        if k not in spec or not isinstance(spec[k], dict):
            continue
        have = {n: m[k] for n, m in results.items() if not math.isnan(m[k])}
        if not have:  # a spec'd metric that no trace measured is a failure; one that only some traces measure is fine
            rows.append((f"all:{k}", "not measured", "a value", False))
            continue
        for n, v in have.items():
            ok, want = check_metric(k, v, spec[k])
            rows.append((f"{n}:{k}", fmt(v), want, ok))
    max_spread = spec.get("max_spread_pct")
    if max_spread is not None:
        for k in METRICS:
            vals = [m[k] for m in results.values() if not math.isnan(m[k])]
            if len(vals) > 1:
                sp = spread_pct(vals)
                rows.append((f"spread:{k}", f"{sp:.3f}%", f"<= {max_spread}%", sp <= float(max_spread) + 1e-9))

    failed = 0
    if rows:
        print()
        w = max(len(r[0]) for r in rows)
        for name, got, want, ok in rows:
            print(f"{name:<{w}}  {got:>12}  want {want:<18} {'PASS' if ok else 'FAIL'}")
            failed += 0 if ok else 1
    if a.json:
        Path(a.json).write_text(json.dumps({"metrics": results, "failed": failed, "checks": len(rows)}, indent=2), encoding="utf-8")
    if a.plot:
        print(plot(paths, a.plot))
    if not rows:
        print("RESULT: OK metrics only")
        return 0
    print(f"RESULT: {'OK' if not failed else 'FAIL'} {len(rows)} checks" if not failed else f"RESULT: FAIL {failed}/{len(rows)} checks")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
