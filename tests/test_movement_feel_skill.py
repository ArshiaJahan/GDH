"""Jump Street (movement-feel): design math round-trip and arc analysis on synthetic traces. Offline, tmp_path only."""
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

SK = Path(__file__).resolve().parents[1] / "skills" / "movement-feel"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SK / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


derive = _load("derive")
arcs = _load("analyze_arcs")


# ---- derive.py ---------------------------------------------------------------------------------------------------

def test_forward_gravity_and_jump_speed():
    f = derive.forward(3.0, 0.4)
    assert f["gravity"] == pytest.approx(37.5)
    assert f["jump_speed"] == pytest.approx(15.0)
    assert f["jump_speed"] ** 2 / (2 * f["gravity"]) == pytest.approx(3.0)  # v0^2/2g gives H back
    assert f["jump_speed"] / f["gravity"] == pytest.approx(0.4)             # v0/g gives T back


def test_cut_from_min_height_round_trip():
    f = derive.forward(3.0, 0.4, min_height=0.75)
    assert f["release_cut"] == pytest.approx(0.5)
    assert f["min_height"] == pytest.approx(0.75)
    assert derive.fit(3.0, 0.4, tap_h=f["min_height"])["release_cut"] == pytest.approx(f["release_cut"])


def test_fall_multiplier_round_trip():
    f = derive.forward(3.0, 0.4, fall_mult=1.6)
    back = derive.fit(3.0, 0.4, fall_time=f["fall_time"])
    assert back["fall_gravity_multiplier"] == pytest.approx(1.6)
    assert back["gravity"] == pytest.approx(f["gravity"])


def test_run_ramps_round_trip():
    f = derive.forward(3.0, 0.4, max_speed=8.0, accel_time=0.2, decel_time=0.1)
    assert f["accel"] == pytest.approx(40.0)
    assert f["stop_dist"] == pytest.approx(0.4)
    back = derive.fit(3.0, 0.4, max_speed=8.0, accel_t95=f["accel_t95"], stop_dist=f["stop_dist"])
    assert back["accel_time"] == pytest.approx(0.2)
    assert back["decel_time"] == pytest.approx(0.1)


def test_forward_rejects_bad_input():
    with pytest.raises(ValueError):
        derive.forward(0, 0.4)
    with pytest.raises(ValueError):
        derive.forward(3.0, 0.4, cut=1.5)
    with pytest.raises(ValueError):
        derive.forward(3.0, 0.4, min_height=4.0)
    with pytest.raises(ValueError):
        derive.fit(3.0, 0.4, tap_h=5.0)


def test_cli_forward_json_and_spec(tmp_path, capsys):
    spec = tmp_path / "spec.json"
    rc = derive.main(["forward", "--height", "4", "--apex-time", "0.5", "--max-speed", "8", "--accel-time", "0.2",
                      "--decel-time", "0.1", "--json", "--spec-json", str(spec)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["gravity"] == pytest.approx(32.0)
    s = json.loads(spec.read_text())
    assert s["apex_h"]["target"] == 4 and s["stop_dist"]["target"] == pytest.approx(0.4)


def test_cli_usage_errors():
    assert derive.main(["forward", "--height", "-1", "--apex-time", "0.4"]) == 3
    assert derive.main(["forward", "--height", "3"]) == 3
    assert derive.main(["forward", "--height", "3", "--apex-time", "0.4", "--cut", "0.5", "--min-height", "1"]) == 3


# ---- analyze_arcs.py on synthetic traces -----------------------------------------------------------------------

def jump_trace(path: Path, height=3.0, t_apex=0.4, dt=0.02, fall_mult=1.5):
    g, v0 = 2 * height / t_apex ** 2, 2 * height / t_apex
    rows = [(0.0, 0.0, 0.0, 0.0, 0.0, 1)]
    y, vy, t = 0.0, v0, 0.0
    for _ in range(80):
        vn = vy - (g * fall_mult if vy < 0 else g) * dt
        y += (vy + vn) / 2 * dt
        vy = vn
        t += dt
        rows.append((t, 0.0, y, 0.0, vy, 0))
    _write(path, rows)


def run_trace(path: Path, max_speed=8.0, accel=0.2, decel=0.1, dt=0.02):
    rows, x, vx = [(0.0, 0.0, 0.0, 0.0, 0.0, 1)], 0.0, 0.0
    for k in range(1, 130):
        t = k * dt
        if k <= 10 + 50:
            target = max_speed if k > 10 else 0.0
            vn = min(vx + max_speed / accel * dt, target) if k > 10 else 0.0
        else:
            vn = max(vx - max_speed / decel * dt, 0.0)
        x += (vx + vn) / 2 * dt
        vx = vn
        rows.append((t, x, 0.0, vx, 0.0, 1))
    _write(path, rows)


def _write(path, rows):
    path.write_text("t,x,y,vx,vy,grounded\n" + "\n".join(",".join(f"{v:.6f}" for v in r) for r in rows) + "\n")


def test_jump_metrics_match_design(tmp_path):
    p = tmp_path / "jump.csv"
    jump_trace(p)
    m = arcs.analyze(p)
    assert m["apex_h"] == pytest.approx(3.0, abs=0.01)
    assert m["t_apex"] == pytest.approx(0.4, abs=0.002)
    assert m["hang"] == pytest.approx(2 * 0.4 * math.sqrt(0.1), abs=0.03)
    assert math.isnan(m["accel_t95"])


def test_run_metrics_match_design(tmp_path):
    p = tmp_path / "run.csv"
    run_trace(p)
    m = arcs.analyze(p)
    assert m["accel_t95"] == pytest.approx(0.19, abs=0.005)
    assert m["stop_dist"] == pytest.approx(0.4, abs=0.01)
    assert math.isnan(m["apex_h"])


def test_ledge_drop_is_not_a_jump(tmp_path):
    p = tmp_path / "drop.csv"
    _write(p, [(0, 0, 0, 4, 0, 1), (0.02, 0.1, 0, 4, -0.7, 0), (0.04, 0.2, -0.02, 4, -1.4, 0), (0.06, 0.3, -0.06, 4, -2.1, 0)])
    assert math.isnan(arcs.analyze(p)["apex_h"])


SPEC = {"apex_h": {"target": 3.0, "tol_pct": 5}, "t_apex": {"target": 0.4, "tol_pct": 8},
        "accel_t95": {"target": 0.19, "tol_pct": 10}, "stop_dist": {"target": 0.4, "tol_pct": 10}, "max_spread_pct": 2}


def test_cli_pass_case(tmp_path, capsys):
    j, r, s = tmp_path / "jump_60fps.csv", tmp_path / "run_60fps.csv", tmp_path / "spec.json"
    jump_trace(j); run_trace(r)
    s.write_text(json.dumps(SPEC))
    assert arcs.main([str(j), str(r), "--spec", str(s)]) == 0  # each metric is checked where it was measured
    out = capsys.readouterr().out
    assert out.strip().splitlines()[-1] == "RESULT: OK 4 checks"
    assert "PASS" in out and "FAIL" not in out


def test_metric_measured_by_no_trace_fails(tmp_path, capsys):
    j, s = tmp_path / "jump.csv", tmp_path / "spec.json"
    jump_trace(j)
    s.write_text(json.dumps(SPEC))
    assert arcs.main([str(j), "--spec", str(s)]) == 1
    out = capsys.readouterr().out
    assert "all:accel_t95" in out and "RESULT: FAIL 2/4 checks" in out


def test_cli_fail_case_wrong_height(tmp_path, capsys):
    j, s = tmp_path / "jump.csv", tmp_path / "spec.json"
    jump_trace(j, height=3.6)  # 20% too high
    s.write_text(json.dumps({"apex_h": SPEC["apex_h"]}))
    assert arcs.main([str(j), "--spec", str(s)]) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and out.strip().splitlines()[-1] == "RESULT: FAIL 1/1 checks"


def test_spread_across_files(tmp_path, capsys):
    a, b, s = tmp_path / "j_30fps.csv", tmp_path / "j_144fps.csv", tmp_path / "spec.json"
    jump_trace(a, height=3.0); jump_trace(b, height=3.0)
    s.write_text(json.dumps({"apex_h": SPEC["apex_h"], "max_spread_pct": 2}))
    assert arcs.main([str(a), str(b), "--spec", str(s)]) == 0
    out = capsys.readouterr().out
    assert "30" in out and "144" in out  # fps taken from the file names
    jump_trace(b, height=3.3)  # 10% apart -> spread fails even though both are inside the 15% band below
    s.write_text(json.dumps({"apex_h": {"target": 3.15, "tol_pct": 10}, "max_spread_pct": 2}))
    assert arcs.main([str(a), str(b), "--spec", str(s)]) == 1
    assert "spread:apex_h" in capsys.readouterr().out


def test_min_max_bounds_and_metrics_only(tmp_path, capsys):
    j, s = tmp_path / "jump.csv", tmp_path / "spec.json"
    jump_trace(j)
    assert arcs.main([str(j)]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "RESULT: OK metrics only"
    s.write_text(json.dumps({"t_apex": {"min": 0.5, "max": 0.6}}))
    assert arcs.main([str(j), "--spec", str(s)]) == 1


def test_usage_errors(tmp_path):
    assert arcs.main([str(tmp_path / "missing.csv")]) == 3
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    assert arcs.main([str(bad)]) == 3
    assert arcs.main([]) == 3


def test_plot_is_optional(tmp_path, capsys):
    j = tmp_path / "jump.csv"
    jump_trace(j)
    out_png = tmp_path / "p.png"
    assert arcs.main([str(j), "--plot", str(out_png)]) == 0
    out = capsys.readouterr().out
    try:
        import matplotlib  # noqa: F401
        assert out_png.exists()
    except ImportError:
        assert "plot skipped" in out and not out_png.exists()


def test_scripts_run_as_programs(tmp_path):
    j = tmp_path / "jump.csv"
    jump_trace(j)
    r = subprocess.run([sys.executable, str(SK / "scripts" / "analyze_arcs.py"), str(j)], capture_output=True, text=True)
    assert r.returncode == 0 and "RESULT: OK metrics only" in r.stdout
    r = subprocess.run([sys.executable, str(SK / "scripts" / "derive.py"), "forward", "--height", "3", "--apex-time", "0.4"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "gravity" in r.stdout
