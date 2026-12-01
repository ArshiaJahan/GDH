#!/usr/bin/env python3
"""Static physics audit for Unity C# and YAML scenes/prefabs. Python 3.8+ stdlib only.

Usage:
  physics_audit.py --project DIR [--yaml] [--fast-speed N] [--fail-on high|medium|low]
                   [--player-hint REGEX] [--fast-hint REGEX] [--include-tests] [--json]
  physics_audit.py FILE_OR_DIR ...        (same checks on explicit paths)

Rules (id, severity):
  PHYS001 high    transform.position/localPosition/Translate written each frame by a class that uses a Rigidbody
  PHYS002 medium  rb.velocity/linearVelocity/AddForce in Update/LateUpdate (low for ForceMode.Impulse)
  PHYS003 high    velocity assigned from an expression containing Time.deltaTime (velocity is already per second);
                  medium for AddForce(... * Time.deltaTime)
  PHYS004 medium  Rigidbody MovePosition/MoveRotation in Update/LateUpdate
  PHYS005 medium  (--yaml) Rigidbody/Rigidbody2D with m_Interpolate: 0 on a player/camera-followed body (name hint)
  PHYS006 medium  (--yaml) m_CollisionDetection: 0 (Discrete) on a fast body (name hint); and C# speed fields
                  above --fast-speed (default 30 u/s) in a Rigidbody class that never sets collision detection
  PHYS007 low     UnityEngine.Random in gameplay code and no Random.InitState anywhere in the scanned code
  PHYS008 low     Time.time inside FixedUpdate (use Time.fixedTime)
Suppress a finding with "// physics-audit: ignore PHYS00x" on the same or the previous line.
Assets/Harness, Editor and Tests folders are skipped unless --include-tests.

Output: one line per finding "file:line [SEV] RULE message | fix: hint", then
"RESULT: OK <n> findings" or "RESULT: FAIL <h> high ..." (with --json: JSON on stdout, RESULT on stderr).
Exit: 0 = nothing at or above --fail-on (default high), 1 = findings, 2 = usage error.
"""
import argparse
import json
import os
import re
import sys

SEV_ORDER = {"low": 0, "medium": 1, "high": 2}

HINTS = {
    "PHYS001": "move through the Rigidbody (MovePosition / velocity in FixedUpdate); keep transform writes for teleports only",
    "PHYS002": "read input in Update, store it, apply velocity/forces in FixedUpdate",
    "PHYS003": "velocity is units per second: drop Time.deltaTime (it is only for per-frame position deltas)",
    "PHYS004": "call MovePosition from FixedUpdate and enable Interpolate",
    "PHYS005": "set Interpolate to Interpolate on bodies the player or camera follows",
    "PHYS006": "set Collision Detection to Continuous (or Continuous Speculative for 3D kinematic/2D) on fast bodies",
    "PHYS007": "seed with Random.InitState(seed) or use a seeded generator so runs can be reproduced",
    "PHYS008": "use Time.fixedTime in physics code",
}

SKIP_METHOD_NAMES = {"if", "while", "for", "foreach", "switch", "using", "lock", "catch", "fixed", "return", "else", "new"}
RB_USE = re.compile(r"\bRigidbody(?:2D)?\b|typeof\(\s*Rigidbody")
TRANSFORM_WRITE = re.compile(
    r"\btransform\s*\.\s*(?:position|localPosition)\s*(?:=|\+=|-=)(?!=)|\btransform\s*\.\s*(?:Translate|SetPositionAndRotation)\s*\(")
VEL_WRITE = re.compile(r"\b(?:linearVelocity|velocity)\s*(?:=|\+=|-=)(?!=)")
ADDFORCE = re.compile(r"\b(?:AddForce|AddForceAtPosition|AddTorque|AddRelativeForce)\s*\(")
MOVE = re.compile(r"\b(?:MovePosition|MoveRotation)\s*\(")
RANDOM = re.compile(r"(?<![\w.])(?:UnityEngine\s*\.\s*)?Random\s*\.\s*(?:Range|value|insideUnitCircle|insideUnitSphere|onUnitSphere|rotation|ColorHSV)\b")
SPEED_FIELD = re.compile(r"\b\w*(?:[sS]peed|[vV]elocity)\w*\s*=\s*(-?\d+(?:\.\d+)?)f?\s*;")
VEL_MULT = re.compile(r"\*\s*(\d+(?:\.\d+)?)f?\b")
METHOD = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|internal|static|override|virtual|async|sealed|new|unsafe|extern)\s+)*"
    r"([\w<>\[\],.?]+)\s+(\w+)\s*\(([^;{}()]*)\)\s*(?:where[^{;]*)?\{", re.M)
CLASS = re.compile(r"\b(?:class|struct)\s+(\w+)[^{;]*\{")


def strip_code(text):
    """Blank out comments and string literals, keeping offsets and newlines."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
        elif two == "/*":
            while i < n and text[i:i + 2] != "*/":
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            out.append("  ")
            i += 2
        elif c == '"':
            out.append('"')
            i += 1
            while i < n and text[i] != '"' and text[i] != "\n":
                if text[i] == "\\":
                    out.append(" ")
                    i += 1
                out.append(" ")
                i += 1
            if i < n and text[i] == '"':
                out.append('"')
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)[:n]


def match_brace(s, open_idx):
    depth = 0
    for i in range(open_idx, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(s)


def spans(s):
    methods, classes = [], []
    for m in METHOD.finditer(s):
        if m.group(1) in SKIP_METHOD_NAMES or m.group(2) in SKIP_METHOD_NAMES:
            continue
        o = m.end() - 1
        methods.append((o, match_brace(s, o), m.group(2)))
    for m in CLASS.finditer(s):
        o = m.end() - 1
        classes.append((o, match_brace(s, o), m.group(1)))
    return methods, classes


def innermost(spanlist, pos):
    best = None
    for a, b, name in spanlist:
        if a <= pos <= b and (best is None or a > best[0]):
            best = (a, b, name)
    return best


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def statement(s, pos):
    end = s.find(";", pos)
    return s[pos:end if end != -1 else len(s)]


class Finder:
    def __init__(self, fast_speed, fast_hint, player_hint):
        self.items = []
        self.fast_speed = fast_speed
        self.fast_hint = re.compile(fast_hint, re.I)
        self.player_hint = re.compile(player_hint, re.I)
        self.random_uses = []
        self.seeded = False

    def add(self, path, line, rule, sev, msg, raw_lines):
        for ln in (line, line - 1):
            if 1 <= ln <= len(raw_lines):
                m = re.search(r"physics-audit:\s*ignore\s+([A-Z0-9, ]+)", raw_lines[ln - 1])
                if m and rule in m.group(1):
                    return
        self.items.append({"file": path, "line": line, "rule": rule, "severity": sev, "message": msg, "fix": HINTS[rule]})

    def scan_cs(self, path, text):
        raw_lines = text.split("\n")
        s = strip_code(text)
        if re.search(r"Random\s*\.\s*InitState\s*\(", s):
            self.seeded = True
        methods, classes = spans(s)
        class_rb = {}
        for a, b, name in classes:
            body = s[a:b]
            hdr = s[max(0, a - 200):a]
            class_rb[(a, b)] = bool(RB_USE.search(body) or RB_USE.search(hdr))
        has_collision_mode = {k: bool(re.search(r"collisionDetectionMode|CollisionDetectionMode", s[k[0]:k[1]]))
                              for k in class_rb}

        def ctx(pos):
            m = innermost(methods, pos)
            c = innermost(classes, pos)
            return (m[2] if m else None), (class_rb.get((c[0], c[1]), False) if c else bool(RB_USE.search(s)))

        for m in TRANSFORM_WRITE.finditer(s):
            meth, rb = ctx(m.start())
            if rb and meth in ("Update", "LateUpdate", "FixedUpdate"):
                self.add(path, line_of(s, m.start()), "PHYS001", "high",
                         "transform write in %s on a class that uses a Rigidbody (bypasses physics, causes tunneling and jitter)" % meth, raw_lines)
        for m in VEL_WRITE.finditer(s):
            meth, rb = ctx(m.start())
            if not rb:
                continue
            stmt = statement(s, m.end())
            ln = line_of(s, m.start())
            if "Time.deltaTime" in stmt:
                self.add(path, ln, "PHYS003", "high", "velocity assigned with Time.deltaTime (speed becomes frame-rate dependent)", raw_lines)
            if meth in ("Update", "LateUpdate"):
                self.add(path, ln, "PHYS002", "medium", "velocity written in %s (runs per rendered frame, not per physics step)" % meth, raw_lines)
            for v in VEL_MULT.finditer(stmt):
                if float(v.group(1)) > self.fast_speed:
                    cls = innermost(classes, m.start())
                    if cls and not has_collision_mode.get((cls[0], cls[1]), False):
                        self.add(path, ln, "PHYS006", "medium",
                                 "velocity scaled by %s (> %g u/s) and the class never sets collision detection (default Discrete)" % (v.group(1), self.fast_speed), raw_lines)
                    break
        for m in ADDFORCE.finditer(s):
            meth, rb = ctx(m.start())
            if not rb:
                continue
            stmt = statement(s, m.end())
            ln = line_of(s, m.start())
            if "Time.deltaTime" in stmt:
                self.add(path, ln, "PHYS003", "medium", "AddForce scaled by Time.deltaTime (double scaling; force depends on frame rate)", raw_lines)
            if meth in ("Update", "LateUpdate"):
                sev = "low" if re.search(r"Impulse|VelocityChange", stmt) else "medium"
                self.add(path, ln, "PHYS002", sev, "AddForce in %s (applied per rendered frame, not per physics step)" % meth, raw_lines)
        for m in MOVE.finditer(s):
            meth, rb = ctx(m.start())
            if rb and meth in ("Update", "LateUpdate"):
                self.add(path, line_of(s, m.start()), "PHYS004", "medium", "MovePosition/MoveRotation in %s (target applied once per frame, not per step)" % meth, raw_lines)
        for m in re.finditer(r"\bTime\s*\.\s*time\b", s):
            meth, _ = ctx(m.start())
            if meth == "FixedUpdate":
                self.add(path, line_of(s, m.start()), "PHYS008", "low", "Time.time inside FixedUpdate", raw_lines)
        for m in SPEED_FIELD.finditer(s):
            c = innermost(classes, m.start())
            if not c or not class_rb.get((c[0], c[1])) or has_collision_mode.get((c[0], c[1])):
                continue
            if float(m.group(1)) > self.fast_speed:
                self.add(path, line_of(s, m.start()), "PHYS006", "medium",
                         "speed field %s (> %g u/s) on a Rigidbody class that never sets collision detection" % (m.group(1), self.fast_speed), raw_lines)
        for m in RANDOM.finditer(s):
            self.random_uses.append((path, line_of(s, m.start()), raw_lines))

    def scan_yaml(self, path, text):
        raw_lines = text.split("\n")
        docs = []  # (class_id, file_id, start_line, lines)
        cur = None
        for i, ln in enumerate(raw_lines, 1):
            m = re.match(r"--- !u!(\d+) &(-?\d+)", ln)
            if m:
                cur = [int(m.group(1)), m.group(2), i, []]
                docs.append(cur)
            elif cur is not None:
                cur[3].append((i, ln))
        names = {}
        for cid, fid, _, lines in docs:
            if cid == 1:
                for _, ln in lines:
                    m = re.match(r"\s*m_Name:\s*(.*)", ln)
                    if m:
                        names[fid] = m.group(1).strip()
        for cid, fid, start, lines in docs:
            if cid not in (54, 50):
                continue
            go = None
            fields = {}
            for i, ln in lines:
                m = re.match(r"\s*m_GameObject:\s*\{fileID:\s*(-?\d+)", ln)
                if m:
                    go = m.group(1)
                m = re.match(r"\s*(m_Interpolate|m_CollisionDetection|m_BodyType|m_IsKinematic):\s*(\d+)", ln)
                if m:
                    fields[m.group(1)] = (int(m.group(2)), i)
            name = names.get(go, "")
            if fields.get("m_BodyType", (0, 0))[0] == 2:
                continue
            kinematic = fields.get("m_IsKinematic", (0, 0))[0] == 1 or fields.get("m_BodyType", (0, 0))[0] == 1
            if "m_Interpolate" in fields and fields["m_Interpolate"][0] == 0 and self.player_hint.search(name):
                self.add(path, fields["m_Interpolate"][1], "PHYS005", "medium",
                         "'%s' has Interpolate None but looks player/camera-followed" % name, raw_lines)
            if ("m_CollisionDetection" in fields and fields["m_CollisionDetection"][0] == 0
                    and self.fast_hint.search(name) and not kinematic):
                self.add(path, fields["m_CollisionDetection"][1], "PHYS006", "medium",
                         "'%s' is a fast body with Discrete collision detection" % name, raw_lines)

    def finish(self):
        if not self.seeded:
            for path, ln, raw in self.random_uses:
                self.add(path, ln, "PHYS007", "low", "UnityEngine.Random used and no Random.InitState in the scanned code", raw)
        self.items.sort(key=lambda d: (-SEV_ORDER[d["severity"]], d["file"], d["line"]))


def collect(paths, include_tests, yaml_on):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
            continue
        for root, dirs, names in os.walk(p):
            dirs[:] = [d for d in dirs if d not in ("Library", "Temp", "Logs", "obj", ".git", "Packages", "node_modules")]
            rel = root.replace("\\", "/")
            if not include_tests and re.search(r"/(Editor|Tests|Harness)(/|$)", rel + "/"):
                dirs[:] = []
                continue
            for n in names:
                if n.endswith(".cs") or (yaml_on and n.endswith((".unity", ".prefab"))):
                    files.append(os.path.join(root, n))
    return sorted(files)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Static physics audit for Unity projects")
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--project")
    ap.add_argument("--yaml", action="store_true", help="also scan .unity/.prefab YAML")
    ap.add_argument("--fast-speed", type=float, default=30.0)
    ap.add_argument("--fail-on", choices=["high", "medium", "low"], default="high")
    ap.add_argument("--player-hint", default=r"player|hero|character|protagonist|ship|vehicle|\bcar\b|\bpc\b")
    ap.add_argument("--fast-hint", default=r"bullet|projectile|arrow|missile|rocket|shot|dart|laser|bolt|shell|fast")
    ap.add_argument("--include-tests", action="store_true")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    roots = list(a.paths)
    if a.project:
        roots.append(os.path.join(a.project, "Assets"))
    if not roots:
        print("physics_audit: give --project DIR or paths", file=sys.stderr)
        return 2
    for r in roots:
        if not os.path.exists(r):
            print("physics_audit: not found: %s" % r, file=sys.stderr)
            return 2
    f = Finder(a.fast_speed, a.fast_hint, a.player_hint)
    files = collect(roots, a.include_tests, a.yaml)
    base = os.path.abspath(a.project) if a.project else None
    for p in files:
        try:
            with open(p, encoding="utf-8-sig", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        shown = os.path.relpath(p, base) if base else p
        if p.endswith(".cs"):
            f.scan_cs(shown, text)
        else:
            f.scan_yaml(shown, text)
    f.finish()
    counts = {k: sum(1 for i in f.items if i["severity"] == k) for k in SEV_ORDER}
    bad = [i for i in f.items if SEV_ORDER[i["severity"]] >= SEV_ORDER[a.fail_on]]
    result = ("RESULT: OK %d findings" % len(f.items)) if not bad else (
        "RESULT: FAIL %d high, %d medium, %d low" % (counts["high"], counts["medium"], counts["low"]))
    if a.json:
        print(json.dumps({"files": len(files), "counts": counts, "findings": f.items, "result": result}, indent=2))
        print(result, file=sys.stderr)
    else:
        for i in f.items:
            print("%s:%d [%s] %s %s | fix: %s" % (i["file"], i["line"], i["severity"].upper(), i["rule"], i["message"], i["fix"]))
        print("scanned %d files" % len(files))
        print(result)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
