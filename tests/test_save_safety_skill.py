"""save-safety skill scripts: save_audit.py (static C# scan) and save_diff.py (JSON structural diff)."""
import json
import subprocess
import sys
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "skills" / "save-safety" / "scripts"
AUDIT = SCRIPTS / "save_audit.py"
DIFF = SCRIPTS / "save_diff.py"


def run(script, *args):
    p = subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True)
    return p.returncode, p.stdout


def project(tmp_path, files):
    for rel, text in files.items():
        f = tmp_path / "Assets" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return tmp_path


def rules(out):
    return {ln.split("[", 1)[1].split("]", 1)[0] for ln in out.splitlines() if "[" in ln and ": " in ln}


def test_direct_write_is_high(tmp_path):
    p = project(tmp_path, {"Save.cs": 'class S {\n void W(string json) {\n  File.WriteAllText(Path.Combine(Application.persistentDataPath, "save.json"), json);\n }\n}\n'})
    rc, out = run(AUDIT, p)
    assert rc == 1 and "direct-write" in rules(out)
    assert "Save.cs:3: HIGH" in out.replace("Assets/", "") or "Assets/Save.cs:3: HIGH" in out
    assert out.strip().splitlines()[-1].startswith("RESULT: FAIL")


def test_temp_plus_replace_is_clean(tmp_path):
    p = project(tmp_path, {"Safe.cs": 'class S {\n void W(string json, string path) {\n  File.WriteAllText(path + ".tmp", json);\n  File.Replace(path + ".tmp", path, path + ".bak");\n }\n}\n'})
    rc, out = run(AUDIT, p)
    assert rc == 0 and "direct-write" not in rules(out)


def test_binaryformatter_high(tmp_path):
    p = project(tmp_path, {"B.cs": "using System.Runtime.Serialization.Formatters.Binary;\nclass B { void X(){ var f = new BinaryFormatter(); } }\n"})
    rc, out = run(AUDIT, p)
    assert rc == 1 and "binaryformatter" in rules(out)


def test_playerprefs_blob_medium(tmp_path):
    p = project(tmp_path, {"P.cs": 'class P { void X(object d){ PlayerPrefs.SetString("save", JsonUtility.ToJson(d)); } }\n'})
    rc, out = run(AUDIT, p)
    assert rc == 0 and "playerprefs-blob" in rules(out)
    assert run(AUDIT, tmp_path)[1].strip().splitlines()[-1].startswith("RESULT: OK")


def test_playerprefs_small_values_ok(tmp_path):
    p = project(tmp_path, {"P.cs": 'class P { void X(){ PlayerPrefs.SetFloat("volume", 0.5f); PlayerPrefs.SetInt("lang", 2); } }\n'})
    rc, out = run(AUDIT, p)
    assert rc == 0 and not rules(out)


def test_no_version_field_and_with_version(tmp_path):
    p = project(tmp_path, {
        "Bad.cs": "[System.Serializable]\npublic class PlayerSaveData {\n public int gold;\n}\n",
        "Good.cs": "[System.Serializable]\npublic class ProfileSave {\n public int version;\n public int gold;\n}\n",
        "Other.cs": "[System.Serializable]\npublic class EnemyStats { public int hp; }\n",
    })
    rc, out = run(AUDIT, p)
    assert "no-version" in rules(out)
    assert "Bad.cs:2" in out and "Good.cs" not in out and "Other.cs" not in out


def test_datetime_now_in_save_code(tmp_path):
    p = project(tmp_path, {"D.cs": 'class D { string stamp; void Save(){ stamp = DateTime.Now.ToString(); File.Replace("a","b","c"); } }\n'})
    rc, out = run(AUDIT, p)
    assert "datetime-now" in rules(out)
    p2 = tmp_path / "other"
    project(p2, {"U.cs": 'class D { void Save(){ var t = System.DateTime.UtcNow; } }\n'})
    assert "datetime-now" not in rules(run(AUDIT, p2)[1])


def test_swallowed_exceptions(tmp_path):
    p = project(tmp_path, {
        "L.cs": "class L {\n void A(){\n  try { var j = File.ReadAllText(p); data = JsonUtility.FromJson<D>(j); }\n  catch (Exception) { }\n }\n"
                " D B(){\n  try { return JsonUtility.FromJson<D>(File.ReadAllText(p)); }\n  catch { return null; }\n }\n"
                " void C(){\n  try { data = JsonUtility.FromJson<D>(File.ReadAllText(p)); }\n  catch (Exception e) { Debug.LogError(e); TryBackup(); }\n }\n}\n"
    })
    rc, out = run(AUDIT, p)
    assert rc == 1
    assert "L.cs:4: HIGH [swallowed-load]" in out
    assert "L.cs:8: MEDIUM [swallowed-return]" in out
    assert "L.cs:12" not in out


def test_comments_and_strings_ignored(tmp_path):
    p = project(tmp_path, {"C.cs": '// BinaryFormatter is bad\nclass C { string s = "File.WriteAllText save {"; /* File.WriteAllText(persistentDataPath) */ }\n'})
    rc, out = run(AUDIT, p)
    assert rc == 0 and not rules(out)


def test_clean_project_passes_and_json_and_skips(tmp_path):
    p = project(tmp_path, {
        "Ok.cs": "class Ok { int x; }\n",
        "Editor/Tool.cs": "class T { void X(){ var f = new BinaryFormatter(); } }\n",
        "Tests/T.cs": "class T { void X(){ var f = new BinaryFormatter(); } }\n",
    })
    out_json = tmp_path / "out.json"
    rc, out = run(AUDIT, p, "--json", out_json)
    assert rc == 0 and out.strip().splitlines()[-1] == "RESULT: OK 0 high, 0 medium in 1 files"
    assert json.loads(out_json.read_text())["findings"] == []
    rc, out = run(AUDIT, p, "--include-editor")
    assert rc == 1


def test_audit_usage_error(tmp_path):
    assert run(AUDIT)[0] == 2
    assert run(AUDIT, tmp_path / "nope")[0] == 2


# ---------------------------------------------------------------- save_diff
def write(path, obj):
    path.write_text(json.dumps(obj))
    return path


def test_diff_identical_and_different(tmp_path):
    a = write(tmp_path / "a.json", {"name": "Ada", "gold": 1, "items": [{"id": "x", "n": 1}], "t": None})
    b = write(tmp_path / "b.json", {"name": "Ada", "gold": 1, "items": [{"id": "x", "n": 1}], "t": None})
    rc, out = run(DIFF, a, b)
    assert rc == 0 and out.strip() == "RESULT: OK identical"
    c = write(tmp_path / "c.json", {"name": "Bob", "gold": "1", "items": [{"id": "x", "n": 2}, {}], "extra": 1})
    rc, out = run(DIFF, a, c)
    assert rc == 1
    for want in ["name: 'Ada' != 'Bob'", "gold: type number != str", "items: length 1 != 2", "items[0].n: 1 != 2", "extra: only in B", "t: only in A"]:
        assert want in out, out
    assert out.strip().splitlines()[-1] == "RESULT: FAIL 6 differences"


def test_diff_tolerance_and_ignore(tmp_path):
    a = write(tmp_path / "a.json", {"x": 1.0, "ts": "a"})
    b = write(tmp_path / "b.json", {"x": 1.00005, "ts": "b"})
    assert run(DIFF, a, b)[0] == 1
    assert run(DIFF, a, b, "--tol", "1e-3", "--ignore", "ts")[0] == 0


def envelope(v, payload, ts):
    crc = "%08x" % (zlib.crc32(f"{v}\n{ts}\n{payload}".encode()) & 0xFFFFFFFF)
    return {"version": v, "checksum": crc, "savedAtUtc": ts, "payload": payload}


def test_diff_envelope_unwraps_payload_and_ignores_timestamp(tmp_path):
    a = write(tmp_path / "a.json", envelope(2, json.dumps({"gold": 1, "lvl": 3}), "t1"))
    b = write(tmp_path / "b.json", envelope(2, json.dumps({"gold": 1, "lvl": 3}), "t2"))
    assert run(DIFF, a, b, "--envelope")[0] == 0
    assert run(DIFF, a, b)[0] == 1  # raw diff sees checksum/timestamp
    c = write(tmp_path / "c.json", envelope(2, json.dumps({"gold": 2, "lvl": 3}), "t1"))
    rc, out = run(DIFF, a, c, "--envelope")
    assert rc == 1 and "payload.gold: 1 != 2" in out


def test_diff_bad_input(tmp_path):
    a = write(tmp_path / "a.json", {})
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    assert run(DIFF, a, bad)[0] == 2
    assert run(DIFF, a, tmp_path / "missing.json")[0] == 2
    assert run(DIFF, a, a, "--envelope")[0] == 2
