#!/usr/bin/env python3
"""Jump Street design math: feel targets <-> physics parameters. Stdlib only, Python 3.11+.

  derive.py forward --height 3 --apex-time 0.4 [--cut 0.5 | --min-height 0.75] [--fall-mult 1.5]
                    [--terminal 25] [--max-speed 8 --accel-time 0.2 --decel-time 0.1] [--json] [--spec-json OUT]
  derive.py fit     --apex-h 2.85 --t-apex 0.41 [--fall-time 0.3] [--tap-h 0.8]
                    [--max-speed 8 --accel-t95 0.19] [--stop-dist 0.4] [--json]

forward: targets -> gravity g = 2H/T^2, jump speed v0 = 2H/T, fall gravity, release cut, accel/decel rates.
fit: measured arc numbers -> the parameters that would produce them (use after the probe measured an existing
controller, to see what it effectively is and what to change to reach a target).
Exit 0 ok, 3 usage error.
"""
from __future__ import annotations

import argparse
import json
import math
import sys


def forward(height: float, apex_time: float, cut: float | None = None, min_height: float | None = None,
            fall_mult: float = 1.0, terminal: float | None = None, max_speed: float | None = None,
            accel_time: float | None = None, decel_time: float | None = None) -> dict:
    if height <= 0 or apex_time <= 0:
        raise ValueError("height and apex_time must be > 0")
    g = 2.0 * height / apex_time ** 2
    v0 = 2.0 * height / apex_time
    if cut is None:
        cut = math.sqrt(min_height / height) if min_height is not None else 0.5
    if not 0.0 <= cut <= 1.0:
        raise ValueError("release cut must be within 0..1 (min height cannot exceed jump height)")
    fall_g = g * fall_mult
    out = {
        "height": height, "apex_time": apex_time,
        "gravity": g, "jump_speed": v0,
        "release_cut": cut, "min_height": cut * cut * height,
        "fall_gravity_multiplier": fall_mult, "fall_gravity": fall_g,
        # time to fall back from the apex to the launch height, and total airtime of a full jump
        "fall_time": math.sqrt(2.0 * height / fall_g),
    }
    out["air_time"] = apex_time + out["fall_time"]
    if terminal is not None:
        out["terminal_velocity"] = terminal
        out["terminal_reached_after_drop"] = terminal ** 2 / (2.0 * fall_g)  # drop distance to hit terminal speed
    if max_speed is not None:
        out["max_speed"] = max_speed
        if accel_time is not None:
            out["accel"] = max_speed / accel_time if accel_time > 0 else math.inf
            out["accel_t95"] = 0.95 * accel_time
            out["accel_distance"] = max_speed * accel_time / 2.0
        if decel_time is not None:
            out["decel"] = max_speed / decel_time if decel_time > 0 else math.inf
            out["stop_dist"] = max_speed * decel_time / 2.0
        out["jump_range_flat"] = max_speed * out["air_time"]  # horizontal distance of a full jump at max speed
    return out


def fit(apex_h: float, t_apex: float, fall_time: float | None = None, tap_h: float | None = None,
        max_speed: float | None = None, accel_t95: float | None = None, stop_dist: float | None = None) -> dict:
    """Inverse: measured numbers -> effective parameters. t_apex is measured from the launch."""
    if apex_h <= 0 or t_apex <= 0:
        raise ValueError("apex_h and t_apex must be > 0")
    g = 2.0 * apex_h / t_apex ** 2
    out = {"gravity": g, "jump_speed": 2.0 * apex_h / t_apex, "height": apex_h, "apex_time": t_apex}
    if fall_time is not None:
        if fall_time <= 0:
            raise ValueError("fall_time must be > 0")
        fg = 2.0 * apex_h / fall_time ** 2
        out["fall_gravity"] = fg
        out["fall_gravity_multiplier"] = fg / g
    if tap_h is not None:
        if tap_h < 0 or tap_h > apex_h:
            raise ValueError("tap_h must be within 0..apex_h")
        out["release_cut"] = math.sqrt(tap_h / apex_h)
    if accel_t95 is not None:
        out["accel_time"] = accel_t95 / 0.95
    if stop_dist is not None and max_speed:
        out["decel_time"] = 2.0 * stop_dist / max_speed
    if max_speed is not None:
        out["max_speed"] = max_speed
    return out


def spec_json(f: dict, apex_tol: float = 5.0, t_tol: float = 8.0, run_tol: float = 10.0, spread: float = 2.0) -> dict:
    """The spec file analyze_arcs.py reads."""
    spec: dict = {
        "apex_h": {"target": f["height"], "tol_pct": apex_tol},
        "t_apex": {"target": f["apex_time"], "tol_pct": t_tol},
    }
    if "accel_t95" in f:
        spec["accel_t95"] = {"target": f["accel_t95"], "tol_pct": run_tol}
    if "stop_dist" in f:
        spec["stop_dist"] = {"target": f["stop_dist"], "tol_pct": run_tol}
    spec["max_spread_pct"] = spread
    return spec


def _fmt(d: dict) -> str:
    width = max(len(k) for k in d)
    return "\n".join(f"{k:<{width}}  {v:.6g}" if isinstance(v, float) else f"{k:<{width}}  {v}" for k, v in d.items())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forward", help="targets -> physics parameters")
    f.add_argument("--height", type=float, required=True)
    f.add_argument("--apex-time", type=float, required=True)
    f.add_argument("--cut", type=float)
    f.add_argument("--min-height", type=float, help="height of a tap jump; sets the cut instead of --cut")
    f.add_argument("--fall-mult", type=float, default=1.0)
    f.add_argument("--terminal", type=float)
    f.add_argument("--max-speed", type=float)
    f.add_argument("--accel-time", type=float)
    f.add_argument("--decel-time", type=float)
    f.add_argument("--spec-json", metavar="OUT", help="write the analyze_arcs.py spec for these targets")
    f.add_argument("--json", action="store_true")
    i = sub.add_parser("fit", help="measured numbers -> effective parameters")
    i.add_argument("--apex-h", type=float, required=True)
    i.add_argument("--t-apex", type=float, required=True)
    i.add_argument("--fall-time", type=float)
    i.add_argument("--tap-h", type=float)
    i.add_argument("--max-speed", type=float)
    i.add_argument("--accel-t95", type=float)
    i.add_argument("--stop-dist", type=float)
    i.add_argument("--json", action="store_true")
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 3 if e.code else 0
    try:
        if a.cmd == "forward":
            if a.cut is not None and a.min_height is not None:
                raise ValueError("give --cut or --min-height, not both")
            out = forward(a.height, a.apex_time, a.cut, a.min_height, a.fall_mult, a.terminal,
                          a.max_speed, a.accel_time, a.decel_time)
            if a.spec_json:
                with open(a.spec_json, "w", encoding="utf-8") as fh:
                    json.dump(spec_json(out), fh, indent=2)
                    fh.write("\n")
        else:
            out = fit(a.apex_h, a.t_apex, a.fall_time, a.tap_h, a.max_speed, a.accel_t95, a.stop_dist)
    except ValueError as e:
        print(f"derive.py: {e}", file=sys.stderr)
        return 3
    print(json.dumps(out, indent=2) if a.json else _fmt(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
