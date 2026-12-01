#!/usr/bin/env python3
"""Structural diff of two JSON save files: prints the path of every differing value.

Usage:
  save_diff.py A.json B.json [--envelope] [--ignore KEY]... [--tol 1e-4] [--max N]
  --envelope   both files are Harness.Save envelopes {version, checksum, savedAtUtc, payload}: the payload string is
               parsed and diffed; savedAtUtc and checksum are ignored; a version difference is still reported.
  --ignore     key name (any depth) or full path to skip; repeatable.
  --tol        absolute tolerance for numbers (default 0 = exact).
Output lines: `<path>: <a> != <b>`, `<path>: only in A|B`, `<path>: type int != str`, `<path>: length 3 != 4`.
Last line: `RESULT: OK identical` (exit 0) or `RESULT: FAIL <n> differences` (exit 1). Exit 2: usage or unreadable JSON.
Python 3.9+ stdlib only.
"""
import argparse
import json
import sys


def load(path, envelope):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        print(f"error: cannot read {path}: {e}", file=sys.stderr)
        sys.exit(2)
    if envelope:
        if not isinstance(data, dict) or "payload" not in data:
            print(f"error: {path} is not an envelope (no 'payload')", file=sys.stderr)
            sys.exit(2)
        payload = data["payload"]
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError as e:
                print(f"error: {path} payload is not JSON: {e}", file=sys.stderr)
                sys.exit(2)
        data = {"version": data.get("version"), "payload": payload}
    return data


def tname(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    return type(v).__name__ if v is not None else "null"


def diff(a, b, path, out, ignore, tol):
    if path in ignore or path.rsplit(".", 1)[-1].split("[")[0] in ignore:
        return
    ta, tb = tname(a), tname(b)
    if ta != tb:
        out.append(f"{path or '$'}: type {ta} != {tb}")
        return
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else k
            if k not in b:
                if p not in ignore and k not in ignore:
                    out.append(f"{p}: only in A")
            elif k not in a:
                if p not in ignore and k not in ignore:
                    out.append(f"{p}: only in B")
            else:
                diff(a[k], b[k], p, out, ignore, tol)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(f"{path or '$'}: length {len(a)} != {len(b)}")
        for i in range(min(len(a), len(b))):
            diff(a[i], b[i], f"{path}[{i}]", out, ignore, tol)
    elif ta == "number":
        if abs(a - b) > tol:
            out.append(f"{path or '$'}: {a} != {b}")
    elif a != b:
        out.append(f"{path or '$'}: {a!r} != {b!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="structural diff of two JSON save files")
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--envelope", action="store_true")
    ap.add_argument("--ignore", action="append", default=[])
    ap.add_argument("--tol", type=float, default=0.0)
    ap.add_argument("--max", type=int, default=200)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    a, b = load(args.a, args.envelope), load(args.b, args.envelope)
    out = []
    diff(a, b, "", out, set(args.ignore), args.tol)
    for line in out[: args.max]:
        print(line)
    if len(out) > args.max:
        print(f"... {len(out) - args.max} more")
    if out:
        print(f"RESULT: FAIL {len(out)} differences")
        return 1
    print("RESULT: OK identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
