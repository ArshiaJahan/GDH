#!/usr/bin/env python3
"""Jitter metric from TraceWriter CSVs (t, render_<axis>, physics_<axis>, ...). Python 3.8+ stdlib only.

Usage:
  jitter_report.py CSV... [--baseline CSV...] [--axis x|y|z] [--threshold 0.05] [--skip-seconds 0.2]
                   [--regress-pct 10] [--json]

Metric: for rendered positions x_i at times t_i, v_i = (x_i - x_{i-1}) / (t_i - t_{i-1}); the jitter is
rms(v_{i+1} - v_i) / mean(|v|). That is the RMS of the second difference of the rendered position (per frame),
normalised by the per-frame step, so 0 = perfectly smooth, 0.05 = 5% of a step. Frames with a repeated t are
dropped. Rows before --skip-seconds are ignored (spawn/settle). Rows with a NaN or empty value are dropped.

The motion axis is --axis, or the axis whose render_<axis> column travels furthest. "lag" is the mean
|render - physics| on that axis (info only).

Without --baseline each file is judged against --threshold (default 0.05). With --baseline the files are paired in
order (or by file name when names match): the after file must also be within --regress-pct (default 10) of the
baseline or better, and the table shows before, after, change.

Exit: 0 = all within limits, 1 = a file over threshold or regressed, 2 = usage/input error.
Last line: RESULT: OK <n> files | RESULT: FAIL <k>/<n> files (with --json: JSON on stdout, RESULT on stderr).
"""
import argparse
import csv
import json
import math
import os
import sys


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError("%s: no rows" % path)
    if "t" not in rows[0]:
        raise ValueError("%s: no 't' column" % path)
    return rows


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def pick_axis(rows, axis):
    cols = [c for c in rows[0] if c.startswith("render_")]
    if not cols:
        raise ValueError("no render_<axis> column")
    if axis:
        if "render_" + axis not in cols:
            raise ValueError("no render_%s column (have %s)" % (axis, ", ".join(cols)))
        return axis
    best, best_travel = None, -1.0
    for c in cols:
        vals = [num(r[c]) for r in rows]
        vals = [v for v in vals if v is not None]
        travel = (max(vals) - min(vals)) if vals else 0.0
        if travel > best_travel:
            best, best_travel = c[len("render_"):], travel
    return best


def measure(path, axis, skip):
    rows = load(path)
    ax = pick_axis(rows, axis)
    pts = []
    for r in rows:
        t, x = num(r["t"]), num(r.get("render_" + ax))
        if t is None or x is None or t < skip:
            continue
        if pts and t <= pts[-1][0]:
            continue
        pts.append((t, x, num(r.get("physics_" + ax))))
    if len(pts) < 4:
        raise ValueError("%s: need at least 4 usable rows, got %d" % (path, len(pts)))
    v = [(pts[i][1] - pts[i - 1][1]) / (pts[i][0] - pts[i - 1][0]) for i in range(1, len(pts))]
    mean_v = sum(abs(a) for a in v) / len(v)
    dv = [v[i + 1] - v[i] for i in range(len(v) - 1)]
    rms = math.sqrt(sum(d * d for d in dv) / len(dv))
    jitter = rms / mean_v if mean_v > 1e-9 else float("nan")
    lag = [abs(p[1] - p[2]) for p in pts if p[2] is not None]
    return {"file": path, "axis": ax, "frames": len(pts), "speed": mean_v, "jitter": jitter,
            "lag": (sum(lag) / len(lag)) if lag else None}


def fmt(v, nd=4):
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else ("%.*f" % (nd, v))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Jitter metric from TraceWriter CSVs")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--baseline", nargs="*", default=[])
    ap.add_argument("--axis")
    ap.add_argument("--threshold", type=float, default=0.05)
    ap.add_argument("--skip-seconds", type=float, default=0.2)
    ap.add_argument("--regress-pct", type=float, default=10.0)
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        after = [measure(p, a.axis, a.skip_seconds) for p in a.files]
        before = [measure(p, a.axis, a.skip_seconds) for p in a.baseline]
    except (OSError, ValueError, KeyError) as e:
        print("jitter_report: %s" % e, file=sys.stderr)
        return 2
    if before and len(before) != len(after):
        by_name = {os.path.basename(b["file"]): b for b in before}
        if not all(os.path.basename(x["file"]) in by_name for x in after):
            print("jitter_report: --baseline count must match files (or share file names)", file=sys.stderr)
            return 2
        before = [by_name[os.path.basename(x["file"])] for x in after]
    failed = 0
    out = []
    for i, r in enumerate(after):
        ok = (not math.isnan(r["jitter"])) and r["jitter"] <= a.threshold
        row = dict(r)
        if before:
            b = before[i]
            row["before"] = b["jitter"]
            if b["jitter"] and not math.isnan(b["jitter"]) and not math.isnan(r["jitter"]):
                row["change_pct"] = (r["jitter"] - b["jitter"]) / b["jitter"] * 100.0
                if row["change_pct"] > a.regress_pct:
                    ok = False
        row["ok"] = ok
        failed += 0 if ok else 1
        out.append(row)
    result = ("RESULT: OK %d files" % len(out)) if not failed else ("RESULT: FAIL %d/%d files" % (failed, len(out)))
    if a.json:
        print(json.dumps({"threshold": a.threshold, "files": out, "result": result}, indent=2))
        print(result, file=sys.stderr)
    else:
        print("%-34s %-4s %7s %9s %9s %9s %9s  %s" % ("file", "axis", "frames", "speed", "jitter", "before", "lag", "verdict"))
        for r in out:
            name = os.path.basename(r["file"])
            ch = ""
            if "change_pct" in r:
                ch = " (%+.0f%%)" % r["change_pct"]
            print("%-34s %-4s %7d %9s %9s %9s %9s  %s%s" % (
                name[:34], r["axis"], r["frames"], fmt(r["speed"], 3), fmt(r["jitter"]), fmt(r.get("before")),
                fmt(r["lag"]), "PASS" if r["ok"] else "FAIL", ch))
        print("threshold: jitter <= %g" % a.threshold)
        print(result)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
