"""bug-repro skill: log_signature.py, check_signature.py, repro_matrix.sh and the shipped templates."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "bug-repro"
SCRIPTS = SKILL / "scripts"
LOG_SIG = SCRIPTS / "log_signature.py"
CHECK = SCRIPTS / "check_signature.py"
MATRIX = SCRIPTS / "repro_matrix.sh"

EDITOR_LOG = """\
Initialize engine version: 6000.3.21f1
[Subsystems] Discovering subsystems at path /x
2026-11-30T20:15:01.123Z NullReferenceException: Object reference not set to an instance of an object
  at Game.Player.Update () [0x00012] in /Users/me/proj/Assets/Scripts/Player.cs:42
  at Game.Util.Do () [0x00001] in /Users/me/proj/Assets/Scripts/Util.cs:7

Ability fired twice at frame 12
UnityEngine.Debug:LogError (object)
Game.Ability:Tick () (at Assets/Scripts/Ability.cs:30)
Game.Runner:Update () (at Assets/Scripts/Runner.cs:9)

[20:15:02] NullReferenceException: Object reference not set to an instance of an object
  at Game.Player.Update () [0x00012] in /Users/me/proj/Assets/Scripts/Player.cs:42
  at Game.Util.Do () [0x00001] in /Users/me/proj/Assets/Scripts/Util.cs:7

Ability fired twice at frame 99
UnityEngine.Debug:LogError (object)
Game.Ability:Tick () (at Assets/Scripts/Ability.cs:30)
Game.Runner:Update () (at Assets/Scripts/Runner.cs:9)

Assets/Scripts/X.cs(12,5): error CS0246: The type or namespace name 'Foo' could not be found
Warning: harmless
Obtained 12 stack frames
0x00007ff (UnityPlayer) foo
"""


def run(*args, env=None):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=env)


def test_log_signature_groups_unity_text_log(tmp_path):
    log = tmp_path / "Editor.log"
    log.write_text(EDITOR_LOG)
    r = run(LOG_SIG, log, "--json")
    assert r.returncode == 0, r.stderr
    body = r.stdout[: r.stdout.rindex("RESULT:")]
    data = json.loads(body)
    groups = {(g["kind"], g["type"]): g for g in data["signatures"]}
    nre = groups[("exception", "NullReferenceException")]
    assert nre["count"] == 2 and nre["first"] < nre["last"]
    assert nre["suspect"] == "Assets/Scripts/Player.cs:42"
    assert [f["method"] for f in nre["frames"]] == ["Game.Player.Update", "Game.Util.Do"]
    err = groups[("error", "LogError")]
    assert err["count"] == 2  # digits in the message are masked, so frame 12 and 99 are one signature
    assert err["suspect"] == "Assets/Scripts/Ability.cs:30"
    assert groups[("compile", "CS0246")]["suspect"] == "Assets/Scripts/X.cs:12"
    assert ("native", "native") in groups
    assert r.stdout.strip().splitlines()[-1].startswith("RESULT: OK 4 signatures (6 occurrences)")


def test_log_signature_text_output_and_filters(tmp_path):
    log = tmp_path / "Player.log"
    log.write_text(EDITOR_LOG)
    r = run(LOG_SIG, log, "--kind", "exception")
    assert r.returncode == 0
    assert "NullReferenceException" in r.stdout and "CS0246" not in r.stdout
    assert "suspect: Assets/Scripts/Player.cs:42" in r.stdout
    assert r.stdout.strip().splitlines()[-1] == "RESULT: OK 1 signatures (2 occurrences)"


def test_log_signature_console_json(tmp_path):
    entries = [
        {"type": "Error", "message": "Cooldown broke", "stackTrace":
         "UnityEngine.Debug:LogError (object)\nGame.Ability:Tick () (at Assets/Scripts/Ability.cs:30)\n"},
        {"type": "Error", "message": "Cooldown broke", "stackTrace":
         "UnityEngine.Debug:LogError (object)\nGame.Ability:Tick () (at Assets/Scripts/Ability.cs:30)\n"},
        {"type": "Error", "message": "ArgumentException: bad arg", "stackTrace":
         "  at Game.Spawner.Spawn () [0x00001] in /p/Assets/Scripts/Spawner.cs:5"},
        {"type": "Error", "message": "Bare error without stack"},
        {"type": "Log", "message": "just info"},
    ]
    f = tmp_path / "console.json"
    f.write_text(json.dumps({"data": {"items": entries}}))
    r = run(LOG_SIG, f, "--json")
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout[: r.stdout.rindex("RESULT:")])
    by = {g["message"]: g for g in data["signatures"]}
    assert by["Cooldown broke"]["count"] == 2
    assert by["Cooldown broke"]["first"] == 1 and by["Cooldown broke"]["last"] == 2
    assert by["Cooldown broke"]["suspect"] == "Assets/Scripts/Ability.cs:30"
    assert by["bad arg"]["type"] == "ArgumentException"
    assert by["bad arg"]["suspect"] == "Assets/Scripts/Spawner.cs:5"
    assert "Bare error without stack" in by
    assert "just info" not in by


def test_log_signature_usage_errors(tmp_path):
    assert run(LOG_SIG).returncode == 3
    assert run(LOG_SIG, tmp_path / "missing.log").returncode == 3
    assert run(LOG_SIG, "--bogus", tmp_path).returncode == 3


def nunit(path, cases):
    """cases: list of (fullname, result, message, site)."""
    body = []
    for name, result, msg, site in cases:
        fail = ""
        if result == "Failed":
            fail = '<failure><message><![CDATA[%s]]></message><stack-trace><![CDATA[at X () in Assets/T.cs:3]]></stack-trace></failure>' % msg
        body.append('<test-case id="1" name="%s" fullname="%s" result="%s" site="%s">%s</test-case>'
                    % (name.split(".")[-1], name, result, site, fail))
    path.write_text('<?xml version="1.0"?><test-run id="2" total="%d" result="Failed"><test-suite type="Assembly">%s</test-suite></test-run>'
                    % (len(cases), "".join(body)))
    return path


T = "Harness.Repro.Tests.ReproPlayModeTest.Ability_DoesNotFireAgain"
SYMPTOM = "ability fired again 0.50s after firing, cooldown is 1.00s\n  Expected: False\n  But was:  True"


def test_check_signature_right_red(tmp_path):
    x = nunit(tmp_path / "r.xml", [(T, "Failed", SYMPTOM, "Test")])
    r = run(CHECK, x, "--test", "Ability_DoesNotFireAgain", "--message", r"fired again .* cooldown is")
    assert r.returncode == 0, r.stdout
    assert "RESULT: RIGHT_RED" in r.stdout


def test_check_signature_passed(tmp_path):
    x = nunit(tmp_path / "r.xml", [(T, "Passed", "", "Test")])
    r = run(CHECK, x, "--test", "Ability_DoesNotFireAgain", "--message", "fired again")
    assert r.returncode == 1
    assert "RESULT: PASSED" in r.stdout


def test_check_signature_wrong_red(tmp_path):
    msg = "System.NullReferenceException : Object reference not set to an instance of an object"
    x = nunit(tmp_path / "r.xml", [(T, "Failed", msg, "Test")])
    r = run(CHECK, x, "--test", "Ability_DoesNotFireAgain", "--message", "fired again")
    assert r.returncode == 2
    assert "NullReferenceException" in r.stdout  # prints the actual message
    assert "RESULT: WRONG_RED" in r.stdout


def test_check_signature_exception_type_and_setup_failure(tmp_path):
    msg = "System.InvalidOperationException : boom"
    x = nunit(tmp_path / "a.xml", [(T, "Failed", msg, "Test")])
    assert run(CHECK, x, "--test", "DoesNotFire", "--exception", "InvalidOperation").returncode == 0
    assert run(CHECK, x, "--test", "DoesNotFire", "--exception", "NullReference").returncode == 2
    y = nunit(tmp_path / "b.xml", [(T, "Failed", SYMPTOM, "SetUp")])
    r = run(CHECK, y, "--test", "DoesNotFire", "--message", "fired again")
    assert r.returncode == 2 and "setup error" in r.stdout
    z = nunit(tmp_path / "c.xml", [(T, "Failed", SYMPTOM + " SetUp noise", "Test")])
    assert run(CHECK, z, "--test", "DoesNotFire", "--message", "fired again", "--not-message", "SetUp").returncode == 2


def test_check_signature_usage(tmp_path):
    x = nunit(tmp_path / "r.xml", [(T, "Passed", "", "Test")])
    assert run(CHECK, x, "--test", "NoSuchTest").returncode == 3
    assert run(CHECK, x).returncode == 3  # --test missing
    assert run(CHECK, tmp_path / "nope.xml", "--test", "X").returncode == 3
    assert run(CHECK).returncode == 3


def test_check_signature_consecutive_passes(tmp_path):
    ok = [nunit(tmp_path / ("p%d.xml" % i), [(T, "Passed", "", "Test")]) for i in range(5)]
    r = run(CHECK, "--expect-pass", "5", *ok, "--test", "DoesNotFire")
    assert r.returncode == 0 and "RESULT: OK 5 consecutive passes" in r.stdout
    assert run(CHECK, "--expect-pass", "6", *ok).returncode == 3          # not enough runs
    bad = nunit(tmp_path / "bad.xml", [(T, "Failed", SYMPTOM, "Test")])
    r = run(CHECK, "--expect-pass", "5", *ok[:4], bad, "--test", "DoesNotFire")
    assert r.returncode == 1 and "bad.xml" in r.stdout
    empty = nunit(tmp_path / "empty.xml", [("Other.Test", "Passed", "", "Test")])
    assert run(CHECK, "--expect-pass", "1", empty, "--test", "DoesNotFire").returncode == 1


def test_check_signature_table_and_fail_rate(tmp_path):
    a = nunit(tmp_path / "REPRO_FPS=60.xml", [(T, "Passed", "", "Test")])
    b = nunit(tmp_path / "REPRO_FPS=144.xml", [(T, "Failed", SYMPTOM, "Test")])
    r = run(CHECK, "--table", a, b, tmp_path / "REPRO_FPS=30.xml", "--test", "DoesNotFire")
    assert r.returncode == 0
    assert "REPRO_FPS=144" in r.stdout and "RED" in r.stdout and "green" in r.stdout and "no-result" in r.stdout
    assert "FAIL RATE: 1/2" in r.stdout


def fake_runner(tmp_path):
    """A stand-in for unity.sh: writes a results XML that is red only when REPRO_FPS >= 100."""
    script = tmp_path / "fake_unity.sh"
    script.write_text(r'''#!/usr/bin/env bash
while [ $# -gt 0 ]; do case "$1" in --results) OUT="$2"; shift 2;; *) shift;; esac; done
mkdir -p "$(dirname "$OUT")"
if [ "${REPRO_FPS:-60}" -ge 100 ]; then
 echo '<test-run total="1"><test-case name="T" fullname="Ns.T" result="Failed" site="Test"><failure><message><![CDATA[ability fired again 0.50s after firing]]></message></failure></test-case></test-run>' > "$OUT"; exit 2
else
 echo '<test-run total="1"><test-case name="T" fullname="Ns.T" result="Passed" site="Test"></test-case></test-run>' > "$OUT"; exit 0
fi
''')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


def test_matrix_help_and_dry_run(tmp_path):
    h = subprocess.run(["bash", MATRIX, "--help"], capture_output=True, text=True)
    assert h.returncode == 0 and "--vary" in h.stdout
    r = subprocess.run(["bash", MATRIX, "--project", tmp_path, "--filter", "T", "--vary", "REPRO_FPS=30,144",
                        "--vary", "REPRO_SEED=1,2", "--dry-run"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    lines = [l for l in r.stdout.splitlines() if l.startswith("DRY-RUN")]
    assert len(lines) == 4
    assert "env REPRO_FPS=144 REPRO_SEED=2" in lines[-1] and "test playmode --filter T" in lines[-1]
    assert r.stdout.strip().splitlines()[-1] == "RESULT: OK dry-run 4 runs"
    assert not (tmp_path / "Logs").exists()  # dry run writes nothing


def test_matrix_usage_errors(tmp_path):
    for args in ([], ["--project", str(tmp_path)], ["--project", str(tmp_path), "--filter", "T", "--vary", "nonsense"],
                 ["--project", str(tmp_path), "--filter", "T", "--vary", "A=1,2,3", "--repeat", "20", "--dry-run"]):
        assert subprocess.run(["bash", MATRIX, *args], capture_output=True, text=True).returncode == 3


def test_matrix_runs_and_tables(tmp_path):
    out = tmp_path / "out"
    r = subprocess.run(["bash", MATRIX, "--project", tmp_path, "--filter", "T", "--runner", fake_runner(tmp_path),
                        "--vary", "REPRO_FPS=30,60,144", "--out", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL RATE: 1/3" in r.stdout
    rows = {l.split()[0]: l.split()[1] for l in r.stdout.splitlines() if l.startswith("REPRO_FPS=")}
    assert rows == {"REPRO_FPS=30": "green", "REPRO_FPS=60": "green", "REPRO_FPS=144": "RED"}
    assert r.stdout.strip().splitlines()[-1] == "RESULT: OK 3 runs (1 red)"
    assert (out / "REPRO_FPS=144.xml").exists() and (out / "table.txt").exists()


def test_matrix_repeat_labels(tmp_path):
    r = subprocess.run(["bash", MATRIX, "--project", tmp_path, "--filter", "T", "--runner", fake_runner(tmp_path),
                        "--repeat", "3", "--out", tmp_path / "o"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "default#3" in r.stdout and "FAIL RATE: 0/3" in r.stdout


def test_matrix_no_results_fails(tmp_path):
    dead = tmp_path / "dead.sh"
    dead.write_text("#!/usr/bin/env bash\nexit 1\n")
    dead.chmod(0o755)
    r = subprocess.run(["bash", MATRIX, "--project", tmp_path, "--filter", "T", "--runner", dead, "--out", tmp_path / "o"],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "RESULT: FAIL" in r.stdout


def test_skill_files_and_templates():
    text = (SKILL / "SKILL.md").read_text()
    assert text.startswith("---\nname: bug-repro\n")
    desc = [l for l in text.splitlines() if l.startswith("description:")][0]
    assert len(desc) > 40
    hint = [l for l in text.splitlines() if l.startswith("index-hint:")][0][len("index-hint: "):].strip('"')
    assert len(hint) <= 160
    assert len(text.splitlines()) <= 150
    for section in ("## When to use", "## Inputs", "## One-time setup", "## Procedure", "## Rules",
                    "## Failure handling", "## References", "## Verify"):
        assert section in text
    for ref in ("report-template.md", "triage.md"):
        assert (SKILL / "references" / ref).is_file() and "references/" + ref in text
    t = SKILL / "templates" / "Harness.Repro"
    for rel in ("Runtime/Harness.Repro.asmdef", "Tests/PlayMode/Harness.Repro.Tests.asmdef",
                "Tests/EditMode/Harness.Repro.Tests.EditMode.asmdef"):
        json.loads((t / rel).read_text())
    play = json.loads((t / "Tests/PlayMode/Harness.Repro.Tests.asmdef").read_text())
    assert {"Harness.Scenario", "Harness.Scenario.Tests", "Harness.Repro"} <= set(play["references"])
    cs = (t / "Tests/PlayMode/ReproPlayModeTest.cs").read_text()
    assert 'ScenarioLog.Emit("REPRO", "round"' in cs and "[Ignore" not in cs and "Ignore" not in cs.split("class")[0]
    assert "REPRO_FPS" in (t / "Tests/PlayMode/ReproPlayModeTest.cs").read_text()
    assert "GetEnvironmentVariable" in (t / "Runtime/ReproEnv.cs").read_text()
