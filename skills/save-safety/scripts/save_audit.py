#!/usr/bin/env python3
"""Static scan of a Unity project's C# for save-code risks.

Usage: save_audit.py PROJECT_OR_DIR [--json OUT] [--include-editor] [--include-tests]
Scans Assets/ (or the folder itself when it has no Assets/) for *.cs; skips Library, Temp, Packages, Logs, obj,
Editor and Tests folders unless asked.

Rules (id, severity):
  direct-write      high    File.WriteAllText/WriteAllBytes/File.Create/OpenWrite/StreamWriter onto a save path
                            in a file that never uses File.Replace/File.Move (no temp + replace)
  binaryformatter   high    BinaryFormatter (remote code execution on tampered files; removed from .NET 9)
  swallowed-load    high    try around load/parse code whose catch is empty (player silently loses the save)
  swallowed-return  medium  catch around load code that only returns null/false/default (no log, no backup attempt)
  playerprefs-blob  medium  PlayerPrefs.SetString holding JSON/serialized/base64 data (size limits, registry on Windows)
  no-version        medium  [Serializable] save-like class without a version field (heuristic)
  datetime-now      medium  DateTime.Now in save code (local time; use DateTime.UtcNow or a UTC ticks/ISO string)
Output: `file:line: SEVERITY [rule] message`, last line `RESULT: OK ...` or `RESULT: FAIL ...`.
Exit: 1 if any high, 0 otherwise, 2 usage error. Python 3.9+ stdlib only.
"""
import json
import os
import re
import sys

SKIP_DIRS = {"Library", "Temp", "Packages", "Logs", "obj", "bin", ".git", "node_modules"}
SAVEISH = re.compile(r"persistentDataPath|[Ss]ave|[Ss]lot|[Pp]rofile|[Pp]rogress|savegame", re.I)
WRITE_CALL = re.compile(
    r"\bFile\.(WriteAllText|WriteAllBytes|WriteAllLines|Create|OpenWrite|AppendAllText)\s*\(|"
    r"\bnew\s+StreamWriter\s*\(|\bnew\s+FileStream\s*\([^;]*FileMode\.(Create|Truncate|OpenOrCreate)"
)
LOAD_TOKENS = re.compile(
    r"ReadAllText|ReadAllBytes|FromJson|FromJsonOverwrite|Deserialize|File\.Open|OpenRead|PlayerPrefs\.Get|"
    r"\bLoad\w*\s*\(|JsonConvert\.DeserializeObject"
)
SAVE_CLASS = re.compile(r"(Save|Progress|Profile|GameState|PlayerData|GameData)", re.I)
VERSION_FIELD = re.compile(r"\b(int|uint|long|string|short)\s+(_?(save|schema|data|file)?_?version\w*)\b", re.I)


def strip_comments(src):
    """Blank out // and /* */ comments and string contents, keeping newlines (line numbers stay valid)."""
    out, i, n = [], 0, len(src)
    while i < n:
        c, d = src[i], src[i + 1] if i + 1 < n else ""
        if c == "/" and d == "/":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
        elif c == "/" and d == "*":
            while i < n and not (src[i] == "*" and i + 1 < n and src[i + 1] == "/"):
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            out.append("  ")
            i += 2
        elif c == '"':
            verbatim = i > 0 and src[i - 1] == "@"
            out.append('"')
            i += 1
            while i < n:
                if not verbatim and src[i] == "\\":
                    out.append("  ")
                    i += 2
                    continue
                if src[i] == '"':
                    if verbatim and i + 1 < n and src[i + 1] == '"':
                        out.append("  ")
                        i += 2
                        continue
                    break
                ch = src[i]
                out.append("\n" if ch == "\n" else ("_" if ch in "{}/\\;" else ch))
                i += 1
            out.append('"')
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def match_brace(s, open_idx):
    depth = 0
    for j in range(open_idx, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return j
    return -1


def line_of(s, idx):
    return s.count("\n", 0, idx) + 1


def audit_text(raw, name):
    """Return list of (line, severity, rule, message) for one file's text."""
    f = []
    code = strip_comments(raw)
    lines = code.split("\n")
    rawlines = raw.split("\n")
    has_safe = bool(re.search(r"\bFile\.(Replace|Move)\s*\(", code))

    for i, ln in enumerate(lines, 1):
        if "BinaryFormatter" in ln:
            f.append((i, "high", "binaryformatter", "BinaryFormatter is insecure and obsolete; use JSON via the Harness.Save envelope"))
        if WRITE_CALL.search(ln) and not has_safe:
            ctx = " ".join(lines[max(0, i - 4): i + 1])
            if SAVEISH.search(ctx) and "Logs" not in ln and "screenshot" not in ctx.lower():
                f.append((i, "high", "direct-write", "writes straight onto the final path; a crash mid-write destroys the save. Write a temp file in the same folder, flush, then File.Replace (keeps .bak)"))
        if "PlayerPrefs.SetString" in ln and re.search(r"ToJson|Serialize|ToBase64String|Encode", " ".join(lines[i - 1: i + 1])):
            f.append((i, "medium", "playerprefs-blob", "structured/large data in PlayerPrefs; keep PlayerPrefs for small settings and store saves as files"))
        if re.search(r"\bDateTime\.Now\b", ln) and SAVEISH.search(code):
            f.append((i, "medium", "datetime-now", "DateTime.Now is local time and changes with time zone/DST; store DateTime.UtcNow (ISO 8601 'o' or ticks)"))

    # no version field in save-like DTOs
    for m in re.finditer(r"\[\s*(System\.)?Serializable\s*\]\s*(?:\[[^\]]*\]\s*)*(?:public\s+|internal\s+)?(?:sealed\s+)?(?:class|struct)\s+(\w+)[^{;]*\{", code):
        cname = m.group(2)
        if not SAVE_CLASS.search(cname):
            continue
        end = match_brace(code, m.end() - 1)
        body = code[m.end(): end if end > 0 else len(code)]
        if not VERSION_FIELD.search(body):
            f.append((line_of(code, m.start(2)), "medium", "no-version", f"save class {cname} has no version field; add `public int version;` so old files can be migrated"))

    # swallowed exceptions around load code
    for m in re.finditer(r"\btry\s*\{", code):
        t_end = match_brace(code, m.end() - 1)
        if t_end < 0:
            continue
        tbody = code[m.end(): t_end]
        if not LOAD_TOKENS.search(tbody):
            continue
        pos = t_end + 1
        while True:
            c = re.match(r"\s*catch\s*(\([^)]*\))?\s*(when\s*\([^)]*\))?\s*\{", code[pos:])
            if not c:
                break
            ob = pos + c.end() - 1
            cb = match_brace(code, ob)
            if cb < 0:
                break
            body = re.sub(r"\s+", "", code[ob + 1: cb])
            if re.search(r"OperationCanceled|TaskCanceled", c.group(0)):
                pos = cb + 1
                continue
            ln_no = line_of(code, pos + code[pos:].index("catch"))
            if body == "":
                f.append((ln_no, "high", "swallowed-load", "empty catch around load code: a corrupt save vanishes silently; log it, try the .bak, report a typed result"))
            elif re.fullmatch(r"return(null|false|default|default\(\w+\)|new\w+\(\))?;", body):
                f.append((ln_no, "medium", "swallowed-return", "catch around load code returns a default without logging or trying a backup"))
            pos = cb + 1
    return f, rawlines


def iter_cs(root, include_editor, include_tests):
    base = os.path.join(root, "Assets") if os.path.isdir(os.path.join(root, "Assets")) else root
    for dp, dn, fn in os.walk(base):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not (d == "Editor" and not include_editor)
                 and not (d in ("Tests", "Test") and not include_tests)]
        for n in fn:
            if n.endswith(".cs"):
                yield os.path.join(dp, n)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    js = None
    inc_e = "--include-editor" in argv
    inc_t = "--include-tests" in argv
    if "--json" in argv:
        k = argv.index("--json")
        if k + 1 >= len(argv):
            print("error: --json needs a path", file=sys.stderr)
            return 2
        js = argv[k + 1]
        del argv[k: k + 2]
    pos = [a for a in argv if not a.startswith("--")]
    if len(pos) != 1 or not os.path.isdir(pos[0]):
        print("error: give one project folder", file=sys.stderr)
        return 2
    root = os.path.abspath(pos[0])
    findings, nfiles = [], 0
    for p in sorted(iter_cs(root, inc_e, inc_t)):
        nfiles += 1
        try:
            with open(p, "r", encoding="utf-8-sig", errors="replace") as fh:
                raw = fh.read()
        except OSError as e:
            print(f"warning: cannot read {p}: {e}", file=sys.stderr)
            continue
        res, _ = audit_text(raw, p)
        rel = os.path.relpath(p, root)
        for line, sev, rule, msg in res:
            findings.append({"file": rel, "line": line, "severity": sev, "rule": rule, "message": msg})
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda x: (order[x["severity"]], x["file"], x["line"]))
    for x in findings:
        print(f"{x['file']}:{x['line']}: {x['severity'].upper()} [{x['rule']}] {x['message']}")
    nh = sum(1 for x in findings if x["severity"] == "high")
    nm = sum(1 for x in findings if x["severity"] == "medium")
    if js:
        with open(js, "w", encoding="utf-8") as fh:
            json.dump({"files": nfiles, "findings": findings}, fh, indent=2)
    if nh:
        print(f"RESULT: FAIL {nh} high, {nm} medium in {nfiles} files")
        return 1
    print(f"RESULT: OK 0 high, {nm} medium in {nfiles} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
