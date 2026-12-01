"""scenario-kit: scenario_report.py (offline, tmp_path only) plus a few structure checks on the skill folder."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[1] / "skills" / "scenario-kit"
SCRIPT = KIT / "scripts" / "scenario_report.py"


def run(*args):
    p = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


def log(tmp_path, text, name="a.log"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


UNITY = """Loading project
2026-11-30 12:00:01.123 Info: [MOVE] fps=60 jump_height=2.04 hash=abcd
UnityEngine.Debug:Log (object)
[MOVE] fps=30 jump_height=1.98 hash=abcd
[MOVE] fps=144 jump_height=2.01 label="big jump" ok=1
[PHYS] penetration=0.002
[PHYS] penetration=0.004
[bad tag] a=1
plain [lower] x=1 text
"""


def last_line(out):
    return out.strip().splitlines()[-1]


def test_parse_unity_prefixed_lines_and_quoted(tmp_path):
    f = log(tmp_path, UNITY)
    out_json = tmp_path / "o.json"
    rc, out, _ = run("parse", f, "--json", out_json)
    assert rc == 0
    assert last_line(out) == "RESULT: OK 5 records"
    data = json.loads(out_json.read_text())
    assert [r["tag"] for r in data] == ["MOVE", "MOVE", "MOVE", "PHYS", "PHYS"]
    assert data[0]["fields"] == {"fps": "60", "jump_height": "2.04", "hash": "abcd"}
    assert data[2]["fields"]["label"] == "big jump"
    assert data[0]["line"] == 2


def test_parse_tag_filter(tmp_path):
    rc, out, _ = run("parse", log(tmp_path, UNITY), "--tag", "PHYS")
    assert rc == 0 and last_line(out) == "RESULT: OK 2 records"


def test_console_json_input(tmp_path):
    msgs = [{"type": "log", "message": "[MOVE] fps=60 jump_height=2.0"}, {"message": "noise"},
            {"message": "first\n[MOVE] fps=30 jump_height=1.9"}]
    f = tmp_path / "console.json"
    f.write_text(json.dumps(msgs))
    rc, out, _ = run("check", f, "--expect", "count(MOVE) == 2", "--expect", "min(MOVE.jump_height) >= 1.9")
    assert rc == 0 and last_line(out) == "RESULT: OK 2 checks"
    wrapped = tmp_path / "wrapped.json"
    wrapped.write_text(json.dumps({"data": {"messages": msgs}}))
    assert run("check", wrapped, "--expect", "count(MOVE) == 2")[0] == 0


@pytest.mark.parametrize("expr,ok", [
    ("MOVE.fps == 60", False),  # not every record
    ("MOVE[fps=60].jump_height == 2.04", True),
    ("MOVE[fps=60].jump_height != 2.04", False),
    ("MOVE[fps=60].jump_height < 2.05", True),
    ("MOVE[fps=60].jump_height <= 2.04", True),
    ("MOVE[fps=60].jump_height > 2.04", False),
    ("MOVE[fps=60].jump_height >= 2.04", True),
    ("MOVE[fps=60].hash == abcd", True),
    ('MOVE[fps=144].label == "big jump"', True),
    ('MOVE[label="big jump"].fps == 144', True),
    ("MOVE.jump_height >= 1.9", True),
    ("PHYS.penetration < 0.003", False),
])
def test_operators_and_filters(tmp_path, expr, ok):
    rc, out, _ = run("check", log(tmp_path, UNITY), "--expect", expr)
    assert rc == (0 if ok else 1), out
    assert last_line(out) == ("RESULT: OK 1 checks" if ok else "RESULT: FAIL 1/1 checks")


@pytest.mark.parametrize("expr,ok", [
    ("MOVE[fps=60].jump_height ~ 2.0 +-5%", True),
    ("MOVE[fps=60].jump_height ~ 2.0 \u00b12.5%", True),
    ("MOVE[fps=60].jump_height ~ 2.0 +-0.05", True),
    ("MOVE[fps=60].jump_height ~ 2.0 +-0.03", False),
    ("MOVE[fps=60].jump_height ~ 2.0 ±1%", False),
    ("MOVE[fps=60].jump_height ~ 2.0 +/-5%", True),
])
def test_tolerance(tmp_path, expr, ok):
    rc, out, _ = run("check", log(tmp_path, UNITY), "--expect", expr)
    assert rc == (0 if ok else 1), out


def test_tolerance_two_percent_boundary_is_inclusive(tmp_path):
    f = log(tmp_path, "[A] v=102\n")
    assert run("check", f, "--expect", "A.v ~ 100 +-2%")[0] == 0
    assert run("check", f, "--expect", "A.v ~ 100 +-1.9%")[0] == 1


def test_aggregates(tmp_path):
    f = log(tmp_path, UNITY)
    exprs = [
        "min(MOVE.jump_height) == 1.98", "max(MOVE.jump_height) == 2.04", "last(MOVE.jump_height) == 2.01",
        "mean(MOVE.jump_height) ~ 2.01 +-0.001", "count(MOVE) == 3", "count(MOVE[fps=30]) == 1",
        "count(PHYS) >= 2", "count(NOPE) == 0", "max(PHYS.penetration) < 0.01",
    ]
    args = [x for e in exprs for x in ("--expect", e)]
    rc, out, _ = run("check", f, *args)
    assert rc == 0, out
    assert last_line(out) == f"RESULT: OK {len(exprs)} checks"


def test_no_records_fails(tmp_path):
    rc, out, _ = run("check", log(tmp_path, UNITY), "--expect", "NOPE.x == 1", "--expect", "MOVE[fps=999].jump_height > 0",
                     "--expect", "max(NOPE.x) > 0")
    assert rc == 1
    assert out.count("no records") == 3
    assert last_line(out) == "RESULT: FAIL 3/3 checks"


def test_missing_key_fails(tmp_path):
    rc, out, _ = run("check", log(tmp_path, UNITY), "--expect", "MOVE.nonexistent == 1")
    assert rc == 1 and "<missing>" in out


def test_mixed_results_table_and_counts(tmp_path):
    rc, out, _ = run("check", log(tmp_path, UNITY), "--expect", "count(MOVE) == 3", "--expect", "count(MOVE) == 4")
    assert rc == 1
    lines = out.strip().splitlines()
    assert lines[0].split()[0] == "expr" and "actual" in lines[0] and "result" in lines[0]
    assert "PASS" in lines[1] and "FAIL" in lines[2]
    assert lines[-1] == "RESULT: FAIL 1/2 checks"


def test_multiple_logs_are_merged(tmp_path):
    a = log(tmp_path, "[A] v=1\n", "a.log")
    b = log(tmp_path, "[A] v=2\n", "b.log")
    rc, out, _ = run("check", a, b, "--expect", "count(A) == 2")
    assert rc == 0


def test_compare_pass_and_fail(tmp_path):
    a = log(tmp_path, "[MOVE] fps=30 h=2.00\n[MOVE] fps=30 h=2.02\n", "a.log")   # last record wins
    b = log(tmp_path, "[MOVE] fps=60 h=2.05\n", "b.log")
    c = log(tmp_path, "[MOVE] fps=144 h=2.10\n", "c.log")
    rc, out, _ = run("compare", a, b, c, "--key", "MOVE.h", "--tol", "5%")
    assert rc == 0 and last_line(out) == "RESULT: OK 1 checks"
    rc, out, _ = run("compare", a, b, c, "--key", "MOVE.h", "--tol", "2%")
    assert rc == 1 and last_line(out) == "RESULT: FAIL 1/1 checks"
    assert run("compare", a, b, c, "--key", "MOVE.h", "--tol", "0.1")[0] == 0
    assert run("compare", a, b, c, "--key", "MOVE.h", "--tol", "0.05")[0] == 1


def test_compare_where_and_missing(tmp_path):
    a = log(tmp_path, "[MOVE] mode=a h=1\n[MOVE] mode=b h=9\n", "a.log")
    b = log(tmp_path, "[MOVE] mode=a h=1.01\n", "b.log")
    assert run("compare", a, b, "--key", "MOVE.h", "--where", "mode=a", "--tol", "2%")[0] == 0
    c = log(tmp_path, "[OTHER] h=1\n", "c.log")
    rc, out, _ = run("compare", a, c, "--key", "MOVE.h", "--where", "mode=a", "--tol", "50%")
    assert rc == 1 and "no numeric records" in out


@pytest.mark.parametrize("args", [
    [],
    ["bogus"],
    ["check", "{log}"],                                     # no --expect
    ["check", "{log}", "--expect", "MOVE.x"],               # no operator
    ["check", "{log}", "--expect", "move.x == 1"],          # lower-case tag
    ["check", "{log}", "--expect", "MOVE.x =="],            # no value
    ["check", "{log}", "--expect", "MOVE.x ~ 4"],           # no tolerance
    ["check", "{log}", "--expect", "MOVE.x ~ 4 +-"],
    ["check", "{log}", "--expect", "MOVE.x < abc"],
    ["check", "{log}", "--expect", "median(MOVE.x) == 1"],
    ["check", "{log}", "--expect", "MOVE[fps].x == 1"],
    ["check", "{log}", "--expect", "min(MOVE) == 1"],
    ["check", "{log}", "--expect", ""],
    ["check", "{tmp}/missing.log", "--expect", "count(A) == 0"],
    ["compare", "{log}", "--key", "MOVE.x", "--tol", "1%"],  # needs two logs
    ["compare", "{log}", "{log}", "--key", "MOVEx", "--tol", "1%"],
    ["compare", "{log}", "{log}", "--key", "MOVE.x", "--tol", "lots"],
])
def test_usage_errors_exit_3(tmp_path, args):
    f = log(tmp_path, UNITY)
    args = [a.replace("{log}", str(f)).replace("{tmp}", str(tmp_path)) for a in args]
    rc, out, err = run(*args)
    assert rc == 3, (out, err)
    assert "RESULT:" not in out
    assert err.strip()


def test_malformed_expression_message_names_expression(tmp_path):
    rc, _, err = run("check", log(tmp_path, UNITY), "--expect", "MOVE.x ~ 4")
    assert rc == 3 and "MOVE.x ~ 4" in err and "tolerance" in err


def test_result_line_format_is_last_line(tmp_path):
    f = log(tmp_path, UNITY)
    for expr in ("count(MOVE) == 3", "count(MOVE) == 0"):
        rc, out, _ = run("check", f, "--expect", expr)
        assert re.fullmatch(r"RESULT: (OK \d+ checks|FAIL \d+/\d+ checks)", last_line(out))
        assert out.count("RESULT:") == 1


def test_skill_folder_structure():
    text = (KIT / "SKILL.md").read_text(encoding="utf-8")
    assert re.match(r"---\nname: scenario-kit\ndescription: .{40,}\nindex-hint: \".{1,160}\"\nrequires: unity-project\n---\n", text)
    for f in ("Runtime/Harness.Scenario.asmdef", "Runtime/ScenarioLog.cs", "Runtime/TraceWriter.cs", "Runtime/ScenarioRng.cs",
              "Runtime/StateHash.cs", "Runtime/TimeSettingsScope.cs", "Runtime/InputTimeline.cs",
              "Tests/Harness.Scenario.Tests.asmdef", "Tests/ScenarioFixture.cs", "Tests/ScenarioKitSelfTests.cs"):
        assert (KIT / "templates" / "Harness.Scenario" / f).is_file(), f
    assert not list(KIT.rglob("*.meta"))
    for asmdef in KIT.rglob("*.asmdef"):
        json.loads(asmdef.read_text())
