#!/usr/bin/env python3
"""Group the errors in Unity logs by signature.

usage: log_signature.py LOG... [--json] [--top N] [--min-count N] [--kind K]...

LOG is a Unity Editor.log / Player.log / headless-ops log (text), or an MCP for Unity console dump
(console.json: a list of objects with "message" and optionally "stackTrace" and "type"; an object wrapping
such a list under data/entries/messages/logs is accepted too).

A signature is  kind + type + the top 3 stack frames  (method names only, Unity-internal logging frames dropped).
Kinds: exception (NullReferenceException: ... + frames), error (Debug.LogError + frames), compile
(file.cs(12,5): error CS0246), native (crash markers), oom (out-of-memory markers).
For every group the output has the count, first/last occurrence (line number, or entry index for console.json),
the first message and the top frames, mapped to `Assets/...:line` (or Packages/...) when the log has the path.
The "suspect" is the first frame that lives in Assets/.

Options: --json (machine output), --top N (show N groups, default 20), --min-count N, --kind K (repeatable filter).
Exit codes: 0 parsed (zero groups is fine), 3 usage error or unreadable file.
The last line is  RESULT: OK <groups> signatures (<occurrences> occurrences)
Python 3 stdlib only.
"""
import hashlib
import json
import re
import sys

TS_PREFIX = re.compile(r"^(?:\d{4}-\d\d-\d\d[T ][\d:.,]+Z?\s+|\[\d\d:\d\d:\d\d(?:[.,]\d+)?\]\s*)")
EXC_HEADER = re.compile(r"^(?P<type>[A-Za-z_][\w.]*?Exception(?:`\d+)?)(?:\s*:\s*(?P<msg>.*))?$")
COMPILE_ERR = re.compile(r"(?P<path>[^\s(]+\.cs)\((?P<line>\d+),(?P<col>\d+)\):\s*error\s+(?P<code>CS\d+):\s*(?P<msg>.*)")
FRAME_AT = re.compile(r"^(?P<m>.+?)\s*(?:\[0x[0-9a-fA-F]+\])?\s*(?:in\s+(?P<p>.+?):(?P<l>\d+))?\s*$")
FRAME_UNITY = re.compile(r"^(?P<m>[\w.<>`+$]+:[\w.<>`+$]+)\s*\((?P<a>[^)]*)\)(?:\s*\(at\s+(?P<p>.+?):(?P<l>\d+)\))?\s*$")
FRAME_PAREN = re.compile(r"^(?P<m>[\w.<>`+$]+(?:\s[\w.<>`+$]+)?)\s*\((?P<a>[^)]*)\)\s*(?:\[0x[0-9a-fA-F]+\]\s*)?(?:in\s+(?P<p>.+?):(?P<l>\d+)|\(at\s+(?P<p2>.+?):(?P<l2>\d+)\))\s*$")
NOISE_FRAMES = re.compile(r"^(?:UnityEngine\.(?:Debug|Logger|DebugLogHandler|Assertions\.Assert)\b|UnityEngine\.Debug:)")
NATIVE = re.compile(r"(Crash!!!|Caught fatal signal|SIGSEGV|SIGABRT|SIGBUS|EXC_BAD_ACCESS|Fatal Error!|Native Crash Reporting|Obtained \d+ stack frames|=+\s*Native stacktrace)", re.I)
OOM = re.compile(r"(out of memory|Could not allocate memory|OutOfMemoryException|Allocation of \d+ bytes failed)", re.I)
ASSET = re.compile(r"((?:Assets|Packages)/[^\s:)]+\.cs)")


def strip_prefix(line):
    return TS_PREFIX.sub("", line.rstrip("\r\n")).rstrip()


def parse_frame(line):
    """Return (method, path, lineno) or None when the line is not a stack frame."""
    s = line.strip()
    if not s:
        return None
    had_at = bool(re.match(r"^at\s", s))
    s = re.sub(r"^at\s+", "", s)
    for rx in (FRAME_UNITY, FRAME_PAREN, FRAME_AT):
        m = rx.match(s)
        if m:
            g = m.groupdict()
            path = g.get("p") or g.get("p2")
            ln = g.get("l") or g.get("l2")
            meth = re.sub(r"\s*\[0x[0-9a-fA-F]+\]", "", g["m"]).strip()
            # "Ns.Class.Method" or "Class:Method" -> normalise ':' to '.'
            meth = meth.replace(":", ".")
            if rx is FRAME_AT:
                if "(" not in meth or not had_at:
                    continue
                meth = meth.split("(")[0].strip()
            return meth, path, int(ln) if ln else None
    return None


def map_path(path):
    if not path:
        return None
    m = ASSET.search(path.replace("\\", "/"))
    return m.group(1) if m else None


def norm_msg(msg):
    msg = re.sub(r"0x[0-9a-fA-F]+", "0x#", msg)
    msg = re.sub(r"-?\d+(?:\.\d+)?", "#", msg)
    return msg.strip()[:200]


def make_sig(kind, typ, frames, msg=""):
    top = [f["method"] for f in frames if not NOISE_FRAMES.match(f["method"])][:3]
    basis = kind + "|" + typ + "|" + ">".join(top)
    if kind in ("error", "compile", "native", "oom") or not top:
        basis += "|" + norm_msg(msg)
    return hashlib.sha1(basis.encode()).hexdigest()[:10], basis


def frame_dict(f):
    meth, path, ln = f
    mapped = map_path(path)
    d = {"method": meth, "path": mapped or path, "line": ln}
    d["assets"] = bool(mapped and mapped.startswith("Assets/"))
    return d


def parse_text(lines, base=1):
    """Yield entry dicts from text lines. base = number reported for lines[0]."""
    out = []
    i = 0
    n = len(lines)
    pending = None  # (idx, text) last plain message line
    while i < n:
        raw = strip_prefix(lines[i])
        s = raw.strip()
        if not s:
            i += 1
            continue
        cm = COMPILE_ERR.search(s)
        if cm:
            out.append({"kind": "compile", "type": cm["code"], "message": cm["msg"].strip(),
                        "line": base + i, "frames": [{"method": "", "path": map_path(cm["path"]) or cm["path"],
                                                      "line": int(cm["line"]), "assets": bool(map_path(cm["path"]) and map_path(cm["path"]).startswith("Assets/"))}]})
            i += 1
            continue
        em = EXC_HEADER.match(s)
        if em and not parse_frame(s):
            msg = (em["msg"] or "").strip()
            j = i + 1
            frames = []
            cont = 0
            while j < n:
                t = strip_prefix(lines[j])
                if not t.strip():
                    break
                fr = parse_frame(t)
                if fr:
                    frames.append(frame_dict(fr))
                elif frames or cont >= 3 or EXC_HEADER.match(t.strip()):
                    break
                else:
                    cont += 1
                    msg += " | " + t.strip()
                j += 1
            kind = "oom" if OOM.search(em["type"] + " " + msg) else "exception"
            out.append({"kind": kind, "type": em["type"], "message": msg, "line": base + i, "frames": frames})
            i = j
            pending = None
            continue
        if OOM.search(s) or NATIVE.search(s):
            kind = "oom" if OOM.search(s) else "native"
            j = i + 1
            frames = []
            while j < n and len(frames) < 6 and ("0x" in lines[j] or "(" in lines[j]) and lines[j].strip():
                frames.append({"method": strip_prefix(lines[j]).strip()[:120], "path": None, "line": None, "assets": False})
                j += 1
            out.append({"kind": kind, "type": kind, "message": s[:200], "line": base + i, "frames": frames})
            i = j
            pending = None
            continue
        fr = parse_frame(s)
        if fr:
            frames = []
            j = i
            while j < n:
                t = strip_prefix(lines[j])
                f2 = parse_frame(t)
                if not f2:
                    break
                frames.append(frame_dict(f2))
                j += 1
            first = frames[0]["method"] if frames else ""
            if pending and re.match(r"^UnityEngine\.Debug\.(LogError|LogErrorFormat|LogAssertion|LogAssertionFormat)$", first):
                out.append({"kind": "error", "type": "LogError", "message": pending[1], "line": base + pending[0], "frames": frames[1:]})
            pending = None
            i = j
            continue
        pending = (i, s)
        i += 1
    return out


def load_entries(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    stripped = text.lstrip()
    if stripped[:1] in "[{":
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            for k in ("data", "entries", "messages", "logs", "items"):
                v = data.get(k)
                if isinstance(v, dict):
                    for k2 in ("items", "entries", "messages", "logs"):
                        if isinstance(v.get(k2), list):
                            v = v[k2]
                            break
                if isinstance(v, list):
                    data = v
                    break
        if isinstance(data, list):
            res = []
            for idx, e in enumerate(data, 1):
                if not isinstance(e, dict):
                    continue
                msg = str(e.get("message") or e.get("text") or "")
                stack = str(e.get("stackTrace") or e.get("stacktrace") or e.get("stack_trace") or e.get("stack") or "")
                level = str(e.get("type") or e.get("level") or e.get("logType") or "").lower()
                lines = msg.splitlines() + stack.splitlines()
                got = parse_text(lines, 1)
                if not got and level in ("error", "exception", "assert") and msg.strip():
                    got = [{"kind": "error", "type": "LogError", "message": msg.strip().splitlines()[0],
                            "line": 1, "frames": []}]
                for g in got:
                    g["line"] = idx
                res.extend(got)
            return res
    return parse_text(text.splitlines(), 1)


def group(entries):
    groups = {}
    for e in entries:
        sid, basis = make_sig(e["kind"], e["type"], e["frames"], e["message"])
        g = groups.get(sid)
        if g is None:
            tops = [f for f in e["frames"] if not NOISE_FRAMES.match(f["method"])][:3]
            suspect = next((f for f in e["frames"] if f["assets"]), None)
            g = groups[sid] = {"id": sid, "kind": e["kind"], "type": e["type"], "count": 0,
                               "first": e["line"], "last": e["line"], "message": e["message"][:300],
                               "frames": [{"method": f["method"], "at": ("%s:%s" % (f["path"], f["line"])) if f["path"] else None} for f in tops],
                               "suspect": ("%s:%s" % (suspect["path"], suspect["line"])) if suspect else None,
                               "signature": basis}
        g["count"] += 1
        g["first"] = min(g["first"], e["line"])
        g["last"] = max(g["last"], e["line"])
    return sorted(groups.values(), key=lambda g: (-g["count"], g["first"]))


def main(argv):
    args = argv[1:]
    if not args or "-h" in args or "--help" in args:
        print(__doc__.strip())
        return 0 if args else 3
    as_json = False
    top = 20
    min_count = 1
    kinds = set()
    files = []
    i = 0
    try:
        while i < len(args):
            a = args[i]
            if a == "--json":
                as_json = True
            elif a == "--top":
                top = int(args[i + 1]); i += 1
            elif a == "--min-count":
                min_count = int(args[i + 1]); i += 1
            elif a == "--kind":
                kinds.add(args[i + 1]); i += 1
            elif a.startswith("--"):
                raise ValueError("unknown option " + a)
            else:
                files.append(a)
            i += 1
    except (IndexError, ValueError) as ex:
        print("usage error: %s" % ex, file=sys.stderr)
        return 3
    if not files:
        print("usage error: no log given", file=sys.stderr)
        return 3
    entries = []
    for f in files:
        try:
            entries.extend(load_entries(f))
        except OSError as ex:
            print("cannot read %s: %s" % (f, ex), file=sys.stderr)
            return 3
    if kinds:
        entries = [e for e in entries if e["kind"] in kinds]
    groups = [g for g in group(entries) if g["count"] >= min_count]
    total = sum(g["count"] for g in groups)
    if as_json:
        print(json.dumps({"signatures": groups[:top], "groups": len(groups), "occurrences": total}, indent=2))
    else:
        for n, g in enumerate(groups[:top], 1):
            print("#%d [%s] x%d  %s  %s" % (n, g["kind"], g["count"], g["type"], g["id"]))
            print("    first=%s last=%s  %s" % (g["first"], g["last"], g["message"][:160]))
            for fr in g["frames"]:
                print("    at %s%s" % (fr["method"] or "-", "  (%s)" % fr["at"] if fr["at"] else ""))
            if g["suspect"]:
                print("    suspect: %s" % g["suspect"])
    print("RESULT: OK %d signatures (%d occurrences)" % (len(groups), total))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
