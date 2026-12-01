#!/usr/bin/env python3
"""scenario_report.py: read and check "[TAG] k=v ..." records from Unity logs (stdlib only, Python 3.11+).

    scenario_report.py parse   LOG... [--tag T]... [--json OUT]
    scenario_report.py check   LOG... --expect EXPR [--expect EXPR]...
    scenario_report.py compare LOG_A LOG_B [LOG...] --key T.key [--where k=v] --tol 2%|0.01

LOG: a Unity Editor/Player log, a headless-ops log, an MCP console.json (list of objects with a "message"
field) or a scenario.log. A record is a line containing "[TAG] k=v k2="quoted value"" (TAG = [A-Z0-9_]+).
Text before the tag (Unity prefixes, timestamps) is ignored.

EXPR: [agg(]TAG[k=v,k2=v2].key OP value[)]   OP: == != < <= > >= ~      agg: min max mean last count
    ~ takes a tolerance:   hp ~ 4.0 +-5%   |   hp ~ 4.0 +-0.1   (the "plus-minus" sign works too)
Without an aggregate every matching record must satisfy the expression; no matching records = FAIL
(count(...) is the exception: 0 is a valid count).

Last line is always "RESULT: OK <n> checks" or "RESULT: FAIL <failed>/<n> checks".
Exit codes: 0 ok, 1 a check failed, 3 usage error (bad arguments, malformed expression, unreadable log).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 3

TAG_RE = re.compile(r"\[([A-Z0-9_]+)\]")
KV_RE = re.compile(r'\s+([A-Za-z_][A-Za-z0-9_.\-]*)=("(?:[^"\\]|\\.)*"|[^\s"]*)')
NUM_RE = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
AGGS = ("min", "max", "mean", "last", "count")
OPS = ("==", "!=", "<=", ">=", "<", ">", "~")


class UsageError(Exception):
    pass


@dataclass
class Record:
    file: str
    line: int
    tag: str
    fields: dict[str, str]


# --------------------------------------------------------------------------- reading logs


def _unquote(v: str) -> str:
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1].replace('\\"', '"')
    return v


def parse_line(text: str) -> tuple[str, dict[str, str]] | None:
    """First [TAG] on the line that is followed by at least one k=v pair."""
    for m in TAG_RE.finditer(text):
        pos, fields = m.end(), {}
        while True:
            km = KV_RE.match(text, pos)
            if not km:
                break
            fields[km.group(1)] = _unquote(km.group(2))
            pos = km.end()
        if fields:
            return m.group(1), fields
    return None


def _json_messages(data: Any) -> list[str] | None:
    """Messages from an MCP console.json style document, or None if it is not one."""
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            msg = node.get("message")
            if isinstance(msg, str):
                found.append(msg)
                return
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                if isinstance(v, str):
                    found.append(v)
                else:
                    walk(v)

    walk(data)
    return found or None


def read_log(path: str) -> list[Record]:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise UsageError(f"cannot read log '{path}': {e.strerror or e}") from e
    lines: list[str] | None = None
    stripped = text.lstrip()
    if stripped[:1] in ("[", "{") and (p.suffix.lower() == ".json" or stripped[:1] == "{"):
        try:
            lines = _json_messages(json.loads(text))
        except json.JSONDecodeError:
            lines = None  # a text log that happens to start with "[TAG]"
    if lines is None:
        lines = text.splitlines()
        records = []
        for n, ln in enumerate(lines, 1):
            r = parse_line(ln)
            if r:
                records.append(Record(path, n, r[0], r[1]))
        return records
    records = []
    n = 0
    for msg in lines:
        for ln in msg.splitlines() or [""]:
            n += 1
            r = parse_line(ln)
            if r:
                records.append(Record(path, n, r[0], r[1]))
    return records


def read_logs(paths: list[str]) -> list[Record]:
    out: list[Record] = []
    for p in paths:
        out.extend(read_log(p))
    return out


# --------------------------------------------------------------------------- values


def to_num(s: Any) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def values_equal(actual: str, expected: str) -> bool:
    a, e = to_num(actual), to_num(expected)
    if a is not None and e is not None:
        return a == e
    return actual == expected


# --------------------------------------------------------------------------- expressions


@dataclass
class Expr:
    text: str
    agg: str | None
    tag: str
    filters: dict[str, str] = field(default_factory=dict)
    key: str | None = None
    op: str = "=="
    value: str = ""
    tol: float | None = None
    tol_pct: bool = False


def _split_filter(body: str, expr: str) -> dict[str, str]:
    parts, cur, quoted = [], "", False
    for ch in body:
        if ch == '"':
            quoted = not quoted
            cur += ch
        elif ch == "," and not quoted:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if quoted:
        raise UsageError(f"bad expression '{expr}': unterminated quote in filter")
    parts.append(cur)
    out: dict[str, str] = {}
    for part in parts:
        if not part.strip():
            continue
        if "=" not in part:
            raise UsageError(f"bad expression '{expr}': filter item '{part.strip()}' must be k=v")
        k, v = part.split("=", 1)
        k = k.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.\-]*", k):
            raise UsageError(f"bad expression '{expr}': bad filter key '{k}'")
        out[k] = _unquote(v.strip())
    return out


def parse_selector(sel: str, expr: str, need_key: bool) -> tuple[str, dict[str, str], str | None]:
    m = re.fullmatch(r"([A-Z0-9_]+)(?:\[(.*)\])?(?:\.([A-Za-z_][A-Za-z0-9_.\-]*))?", sel.strip())
    if not m:
        raise UsageError(f"bad expression '{expr}': expected TAG[k=v].key, got '{sel.strip()}'")
    tag, body, key = m.group(1), m.group(2), m.group(3)
    if need_key and not key:
        raise UsageError(f"bad expression '{expr}': missing '.key' after the tag")
    return tag, (_split_filter(body, expr) if body is not None else {}), key


def parse_expr(text: str) -> Expr:
    s = text.strip()
    if not s:
        raise UsageError("empty --expect expression")
    agg = None
    m = re.match(r"(min|max|mean|last|count)\(([^()]*)\)\s*(.*)$", s, re.S)
    if m:
        agg, sel, rest = m.group(1), m.group(2), m.group(3)
    elif re.match(r"[a-z]+\(", s):
        raise UsageError(f"bad expression '{text}': unknown aggregate (use min, max, mean, last, count)")
    else:
        # selector ends at the first operator outside the [...] filter
        depth, quoted, i = 0, False, 0
        while i < len(s):
            ch = s[i]
            if ch == '"':
                quoted = not quoted
            elif not quoted:
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                elif depth == 0 and (s[i] in "=!<>~" or s[i].isspace()):
                    break
            i += 1
        sel, rest = s[:i], s[i:]
    tag, filters, key = parse_selector(sel, text, need_key=(agg != "count"))
    rest = rest.strip()
    op = next((o for o in OPS if rest.startswith(o)), None)
    if op is None:
        raise UsageError(f"bad expression '{text}': expected an operator ({' '.join(OPS)}) after the selector")
    rest = rest[len(op):].strip()
    if not rest:
        raise UsageError(f"bad expression '{text}': missing value after '{op}'")
    e = Expr(text=text.strip(), agg=agg, tag=tag, filters=filters, key=key, op=op)
    if op == "~":
        tm = re.fullmatch(rf"({NUM_RE})\s*(?:±|\+-|\+/-)\s*({NUM_RE})\s*(%?)", rest)
        if not tm:
            raise UsageError(f"bad expression '{text}': '~' needs a number and a tolerance, like '~ 4.0 +-5%' or '~ 4.0 +-0.1'")
        e.value, e.tol, e.tol_pct = tm.group(1), abs(float(tm.group(2))), tm.group(3) == "%"
        return e
    e.value = _unquote(rest)
    if op in ("<", "<=", ">", ">=") and to_num(e.value) is None:
        raise UsageError(f"bad expression '{text}': '{op}' needs a numeric value, got '{rest}'")
    if agg and to_num(e.value) is None:
        raise UsageError(f"bad expression '{text}': aggregate '{agg}' compares to a number, got '{rest}'")
    return e


def matches(rec: Record, tag: str, filters: dict[str, str]) -> bool:
    if rec.tag != tag:
        return False
    return all(k in rec.fields and values_equal(rec.fields[k], v) for k, v in filters.items())


def within(actual: float, expected: float, tol: float, pct: bool) -> bool:
    allowed = abs(expected) * tol / 100.0 if pct else tol
    return abs(actual - expected) <= allowed + 1e-12


def compare_value(actual: str, e: Expr) -> bool:
    if e.op == "==":
        return values_equal(actual, e.value)
    if e.op == "!=":
        return not values_equal(actual, e.value)
    a, ev = to_num(actual), to_num(e.value)
    if a is None or ev is None:
        return False
    if e.op == "~":
        assert e.tol is not None
        return within(a, ev, e.tol, e.tol_pct)
    return {"<": a < ev, "<=": a <= ev, ">": a > ev, ">=": a >= ev}[e.op]


def evaluate(e: Expr, records: list[Record]) -> tuple[bool, str]:
    sel = [r for r in records if matches(r, e.tag, e.filters)]
    if e.agg == "count":
        return compare_value(str(len(sel)), e), str(len(sel))
    if not sel:
        return False, "no records"
    assert e.key is not None
    with_key = [r for r in sel if e.key in r.fields]
    if e.agg:
        if not with_key:
            return False, f"no records with key '{e.key}'"
        if e.agg == "last":
            actual = with_key[-1].fields[e.key]
            return compare_value(actual, e), actual
        nums = [to_num(r.fields[e.key]) for r in with_key]
        if any(n is None for n in nums):
            bad = next(r.fields[e.key] for r in with_key if to_num(r.fields[e.key]) is None)
            return False, f"non-numeric '{bad}'"
        vals = [n for n in nums if n is not None]
        value = {"min": min(vals), "max": max(vals), "mean": sum(vals) / len(vals)}[e.agg]
        return compare_value(repr(value), e), fmt(value)
    failures = [r for r in sel if e.key not in r.fields or not compare_value(r.fields[e.key], e)]
    if failures:
        f = failures[0]
        shown = f.fields.get(e.key, "<missing>")
        return False, f"{shown} ({len(failures)}/{len(sel)} fail, first at {Path(f.file).name}:{f.line})"
    return True, f"{sel[-1].fields[e.key]} ({len(sel)} records)"


# --------------------------------------------------------------------------- commands


def print_table(rows: list[tuple[str, str, str]], header: tuple[str, str, str]) -> None:
    allrows = [header] + rows
    w = [max(len(r[i]) for r in allrows) for i in range(3)]
    for r in allrows:
        print(f"{r[0]:<{w[0]}}  {r[1]:<{w[1]}}  {r[2]}")


def finish(ok: int, total: int, what: str = "checks") -> int:
    failed = total - ok
    if failed == 0:
        print(f"RESULT: OK {total} {what}")
        return EXIT_OK
    print(f"RESULT: FAIL {failed}/{total} {what}")
    return EXIT_FAIL


def cmd_parse(args: argparse.Namespace) -> int:
    records = read_logs(args.logs)
    if args.tag:
        records = [r for r in records if r.tag in args.tag]
    for r in records:
        kv = " ".join(f"{k}={v}" if not re.search(r"\s", v) else f'{k}="{v}"' for k, v in r.fields.items())
        print(f"{Path(r.file).name}:{r.line} [{r.tag}] {kv}")
    if args.json:
        data = [{"file": r.file, "line": r.line, "tag": r.tag, "fields": r.fields} for r in records]
        Path(args.json).write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"RESULT: OK {len(records)} records")
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    exprs = [parse_expr(t) for t in args.expect]  # validate everything before reading logs
    records = read_logs(args.logs)
    rows, ok = [], 0
    for e in exprs:
        passed, actual = evaluate(e, records)
        ok += passed
        rows.append((e.text, actual, "PASS" if passed else "FAIL"))
    print_table(rows, ("expr", "actual", "result"))
    return finish(ok, len(exprs))


def parse_tol(text: str) -> tuple[float, bool]:
    m = re.fullmatch(rf"\s*({NUM_RE})\s*(%?)\s*", text)
    if not m:
        raise UsageError(f"bad --tol '{text}': use a percentage like 2% or an absolute number like 0.01")
    return abs(float(m.group(1))), m.group(2) == "%"


def cmd_compare(args: argparse.Namespace) -> int:
    if "." not in args.key:
        raise UsageError(f"bad --key '{args.key}': use TAG.key, for example MOVE.jump_height")
    tag, key = args.key.split(".", 1)
    if not re.fullmatch(r"[A-Z0-9_]+", tag) or not key:
        raise UsageError(f"bad --key '{args.key}': use TAG.key, for example MOVE.jump_height")
    filters: dict[str, str] = {}
    for w in args.where or []:
        filters.update(_split_filter(w, f"--where {w}"))
        if "=" not in w:
            raise UsageError(f"bad --where '{w}': use k=v")
    tol, pct = parse_tol(args.tol)
    rows, values, missing = [], [], 0
    for path in args.logs:
        recs = [r for r in read_log(path) if matches(r, tag, filters) and key in r.fields]
        v = to_num(recs[-1].fields[key]) if recs else None
        if v is None:
            missing += 1
            rows.append((Path(path).name, "no numeric records" if not recs else f"non-numeric '{recs[-1].fields[key]}'", "FAIL"))
        else:
            values.append(v)
            rows.append((Path(path).name, fmt(v), ""))
    passed = False
    if values and not missing:
        spread = max(values) - min(values)
        if pct:
            top = max(abs(max(values)), abs(min(values)))
            measured = (spread / top * 100.0) if top else 0.0
            passed = measured <= tol + 1e-12
            summary = f"spread {measured:.4g}% (tol {tol:g}%)"
        else:
            passed = spread <= tol + 1e-12
            summary = f"spread {spread:.6g} (tol {tol:g})"
    else:
        summary = "cannot compare"
    rows.append((f"{args.key} {summary}", "", "PASS" if passed else "FAIL"))
    print_table(rows, ("log", "value", "result"))
    return finish(1 if passed else 0, 1)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # argparse exits 2 by default; the contract says 3
        raise UsageError(message)


def build_parser() -> argparse.ArgumentParser:
    ap = Parser(prog="scenario_report.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    p = sub.add_parser("parse", help="list records")
    p.add_argument("logs", nargs="+", metavar="LOG")
    p.add_argument("--tag", action="append")
    p.add_argument("--json", metavar="OUT")
    p.set_defaults(fn=cmd_parse)
    c = sub.add_parser("check", help="assert expressions over the records")
    c.add_argument("logs", nargs="+", metavar="LOG")
    c.add_argument("--expect", action="append", required=True, metavar="EXPR")
    c.set_defaults(fn=cmd_check)
    d = sub.add_parser("compare", help="compare one value across logs (e.g. runs at different frame rates)")
    d.add_argument("logs", nargs="+", metavar="LOG")
    d.add_argument("--key", required=True, metavar="TAG.key")
    d.add_argument("--where", action="append", metavar="k=v")
    d.add_argument("--tol", required=True)
    d.set_defaults(fn=cmd_compare)
    return ap


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.cmd == "compare" and len(args.logs) < 2:
            raise UsageError("compare needs at least two logs")
        return args.fn(args)
    except UsageError as e:
        print(f"scenario_report.py: error: {e}", file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as e:  # --help
        return int(e.code or 0)


if __name__ == "__main__":
    sys.exit(main())
