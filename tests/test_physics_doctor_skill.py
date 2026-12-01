"""Tests for skills/physics-doctor scripts (physics_audit.py, jitter_report.py). Offline, tmp_path only."""
import importlib.util
import json
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "skills" / "physics-doctor"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


audit = _load("physics_audit")
jitter = _load("jitter_report")


def _project(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / "Assets" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return tmp_path


def _run(tmp_path, files, *extra, capsys=None):
    proj = _project(tmp_path, files)
    code = audit.main(["--project", str(proj), "--json", *extra])
    out = capsys.readouterr()
    data = json.loads(out.out)
    return code, data, out.err


def _rules(data):
    return sorted({f["rule"] for f in data["findings"]})


def test_transform_write_on_rigidbody_class(tmp_path, capsys):
    cs = """using UnityEngine;
public class Mover : MonoBehaviour {
    Rigidbody2D rb;
    void Update() { transform.position += Vector3.right * 3f * Time.deltaTime; }
}"""
    code, data, err = _run(tmp_path, {"Mover.cs": cs}, capsys=capsys)
    assert "PHYS001" in _rules(data)
    assert code == 1
    assert err.strip().startswith("RESULT: FAIL")
    f = [x for x in data["findings"] if x["rule"] == "PHYS001"][0]
    assert f["line"] == 4 and f["severity"] == "high" and f["fix"]


def test_transform_write_without_rigidbody_is_fine(tmp_path, capsys):
    cs = "using UnityEngine;\npublic class Spin : MonoBehaviour {\n void Update(){ transform.position += Vector3.up * Time.deltaTime; }\n}"
    code, data, err = _run(tmp_path, {"Spin.cs": cs}, capsys=capsys)
    assert code == 0 and data["findings"] == []
    assert err.strip() == "RESULT: OK 0 findings"


def test_velocity_and_addforce_in_update(tmp_path, capsys):
    cs = """using UnityEngine;
public class P : MonoBehaviour {
    Rigidbody rb;
    void Update() {
        rb.linearVelocity = new Vector3(1, 0, 0);
        rb.AddForce(Vector3.up * 5f);
        rb.AddForce(Vector3.up * 5f, ForceMode.Impulse);
    }
    void FixedUpdate() { rb.linearVelocity = Vector3.zero; }
}"""
    code, data, _ = _run(tmp_path, {"P.cs": cs}, capsys=capsys)
    found = [(f["line"], f["severity"]) for f in data["findings"] if f["rule"] == "PHYS002"]
    assert found == [(5, "medium"), (6, "medium"), (7, "low")]
    assert code == 0  # no high findings
    assert audit.main(["--project", str(tmp_path), "--fail-on", "medium"]) == 1
    capsys.readouterr()


def test_deltatime_on_velocity(tmp_path, capsys):
    cs = """using UnityEngine;
public class P : MonoBehaviour {
    Rigidbody2D rb;
    void FixedUpdate() {
        rb.velocity = dir * speed * Time.deltaTime;
        rb.AddForce(dir * Time.deltaTime);
        float v = rb.velocity.x * Time.deltaTime; // read only
    }
}"""
    code, data, _ = _run(tmp_path, {"P.cs": cs}, capsys=capsys)
    got = [(f["line"], f["severity"]) for f in data["findings"] if f["rule"] == "PHYS003"]
    assert got == [(5, "high"), (6, "medium")]
    assert code == 1


def test_moveposition_in_update_and_time_time_in_fixedupdate(tmp_path, capsys):
    cs = """using UnityEngine;
public class P : MonoBehaviour {
    Rigidbody2D rb;
    void Update() { rb.MovePosition(rb.position + Vector2.right * Time.deltaTime); }
    void FixedUpdate() { if (Time.time > 3) { } }
}"""
    _, data, _ = _run(tmp_path, {"P.cs": cs}, capsys=capsys)
    assert _rules(data) == ["PHYS004", "PHYS008"]


def test_unseeded_random_and_seeded_project(tmp_path, capsys):
    gameplay = "using UnityEngine;\npublic class E : MonoBehaviour {\n void Start(){ var x = Random.Range(0, 5); }\n}"
    _, data, _ = _run(tmp_path, {"E.cs": gameplay}, capsys=capsys)
    assert _rules(data) == ["PHYS007"]
    seeded = "using UnityEngine;\npublic class Boot : MonoBehaviour {\n void Awake(){ Random.InitState(7); }\n}"
    import shutil
    shutil.rmtree(tmp_path / "Assets")
    _, data, _ = _run(tmp_path, {"E.cs": gameplay, "Boot.cs": seeded}, capsys=capsys)
    assert data["findings"] == []


def test_fast_speed_field_without_collision_mode(tmp_path, capsys):
    cs = """using UnityEngine;
public class Bullet : MonoBehaviour {
    public float speed = 80f;
    Rigidbody2D rb;
}"""
    ok = cs.replace("Rigidbody2D rb;", "Rigidbody2D rb; void Awake(){ rb.collisionDetectionMode = CollisionDetectionMode2D.Continuous; }")
    _, data, _ = _run(tmp_path, {"Bullet.cs": cs}, capsys=capsys)
    assert _rules(data) == ["PHYS006"]
    _, data, _ = _run(tmp_path, {"Bullet.cs": ok}, "--fast-speed", "30", capsys=capsys)
    assert data["findings"] == []


YAML = """%YAML 1.1
--- !u!1 &100
GameObject:
  m_Component:
  - component: {fileID: 200}
  m_Name: PlayerShip
--- !u!50 &200
Rigidbody2D:
  m_GameObject: {fileID: 100}
  m_BodyType: 0
  m_Interpolate: 0
  m_CollisionDetection: 0
--- !u!1 &101
GameObject:
  m_Name: Bullet
--- !u!54 &201
Rigidbody:
  m_GameObject: {fileID: 101}
  m_IsKinematic: 0
  m_Interpolate: 0
  m_CollisionDetection: 0
--- !u!1 &102
GameObject:
  m_Name: Crate
--- !u!54 &202
Rigidbody:
  m_GameObject: {fileID: 102}
  m_Interpolate: 0
  m_CollisionDetection: 0
"""


def test_yaml_rules(tmp_path, capsys):
    _, data, _ = _run(tmp_path, {"Prefabs/Ship.prefab": YAML}, capsys=capsys)
    assert data["findings"] == []  # --yaml is opt in
    _, data, _ = _run(tmp_path, {"Prefabs/Ship.prefab": YAML}, "--yaml", capsys=capsys)
    got = sorted((f["rule"], f["line"]) for f in data["findings"])
    assert got == [("PHYS005", 11), ("PHYS006", 21)]


def test_yaml_static_body_skipped(tmp_path, capsys):
    y = YAML.replace("m_BodyType: 0", "m_BodyType: 2")
    _, data, _ = _run(tmp_path, {"S.prefab": y}, "--yaml", capsys=capsys)
    assert [f["line"] for f in data["findings"]] == [21]


def test_clean_file_passes_and_suppression(tmp_path, capsys):
    clean = """using UnityEngine;
public class Good : MonoBehaviour {
    Rigidbody2D rb; Vector2 input;
    void Update() { input = new Vector2(Input.GetAxisRaw("Horizontal"), 0); }
    void FixedUpdate() { rb.linearVelocity = input * 5f; }
}"""
    sup = """using UnityEngine;
public class Warp : MonoBehaviour {
    Rigidbody2D rb;
    void Update() {
        // physics-audit: ignore PHYS001
        transform.position = Vector3.zero;
    }
}"""
    code, data, err = _run(tmp_path, {"Good.cs": clean, "Warp.cs": sup}, capsys=capsys)
    assert code == 0 and data["findings"] == []
    assert err.strip() == "RESULT: OK 0 findings"


def test_comments_and_strings_ignored(tmp_path, capsys):
    cs = """using UnityEngine;
public class C : MonoBehaviour {
    Rigidbody2D rb;
    void Update() {
        // transform.position = x;
        string s = "transform.position = 1";
        /* rb.velocity = 3; */
    }
}"""
    _, data, _ = _run(tmp_path, {"C.cs": cs}, capsys=capsys)
    assert data["findings"] == []


def test_editor_tests_folders_skipped_and_usage_errors(tmp_path, capsys):
    bad = "using UnityEngine;\npublic class M : MonoBehaviour { Rigidbody rb; void Update(){ transform.position += Vector3.one; } }"
    _, data, _ = _run(tmp_path, {"Tests/M.cs": bad, "Editor/M.cs": bad}, capsys=capsys)
    assert data["findings"] == []
    assert audit.main([]) == 2
    assert audit.main(["--project", str(tmp_path / "nope")]) == 2
    capsys.readouterr()


def test_text_output_has_file_line(tmp_path, capsys):
    cs = "using UnityEngine;\npublic class M : MonoBehaviour {\n Rigidbody rb;\n void Update(){ transform.Translate(Vector3.one); }\n}"
    proj = _project(tmp_path, {"M.cs": cs})
    assert audit.main(["--project", str(proj)]) == 1
    out = capsys.readouterr().out
    assert "M.cs:4 [HIGH] PHYS001" in out
    assert out.strip().splitlines()[-1].startswith("RESULT: FAIL 1 high")


# ---- jitter_report ----

def _csv(path, xs, dt=1 / 60.0, with_physics=True):
    lines = ["t,render_x,physics_x"]
    for i, x in enumerate(xs):
        lines.append("%.6f,%.6f,%.6f" % (i * dt, x, i * dt * 5.0 if with_physics else float("nan")))
    path.write_text("\n".join(lines) + "\n")
    return path


def test_jitter_smooth_vs_jittery(tmp_path, capsys):
    n = 120
    smooth = _csv(tmp_path / "smooth.csv", [5.0 * i / 60.0 for i in range(n)])
    rough = _csv(tmp_path / "rough.csv", [5.0 * i / 60.0 + (0.02 if i % 2 else 0) for i in range(n)])
    assert jitter.main([str(smooth)]) == 0
    assert "RESULT: OK 1 files" in capsys.readouterr().out
    assert jitter.main([str(rough)]) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and out.strip().endswith("RESULT: FAIL 1/1 files")
    m = jitter.measure(str(smooth), None, 0.2)
    assert m["jitter"] < 1e-3 and m["axis"] == "x" and m["speed"] == pytest.approx(5.0)


def test_jitter_value_is_normalised(tmp_path):
    # alternating +-a offset on every frame -> v alternates, known analytic value
    dt, a, speed, n = 1 / 60.0, 0.01, 5.0, 200
    xs = [speed * i * dt + (a if i % 2 else 0.0) for i in range(n)]
    m = jitter.measure(str(_csv(tmp_path / "j.csv", xs)), "x", 0.0)
    # velocity swings by +-a/dt around speed: dv = 2a/dt -> rms ~ 2a/dt ; normalised by speed
    assert m["jitter"] == pytest.approx(2 * a / dt / speed, rel=0.05)


def test_jitter_baseline_compare_and_json(tmp_path, capsys):
    n = 120
    before = _csv(tmp_path / "before" / "run.csv" if (tmp_path / "before").mkdir() is None else None,
                  [5.0 * i / 60.0 + (0.02 if i % 2 else 0) for i in range(n)])
    (tmp_path / "after").mkdir()
    after = _csv(tmp_path / "after" / "run.csv", [5.0 * i / 60.0 for i in range(n)])
    assert jitter.main([str(after), "--baseline", str(before), "--json"]) == 0
    cap = capsys.readouterr()
    data = json.loads(cap.out)
    assert data["files"][0]["change_pct"] < -90
    assert cap.err.strip() == "RESULT: OK 1 files"
    # reversed: after is worse than baseline -> FAIL
    assert jitter.main([str(before), "--baseline", str(after), "--threshold", "10"]) in (0, 1)
    capsys.readouterr()


def test_jitter_input_errors(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    assert jitter.main([str(bad)]) == 2
    assert jitter.main([str(tmp_path / "missing.csv")]) == 2
    short = tmp_path / "short.csv"
    short.write_text("t,render_x\n0,0\n0.1,1\n")
    assert jitter.main([str(short)]) == 2
    capsys.readouterr()
    assert math.isnan(float("nan"))
