#!/usr/bin/env python3
"""Decide whether a repro test is red for the REPORTED reason ("right red"), or green.

usage:
  check_signature.py RESULTS.xml --test NAME [--message REGEX] [--exception REGEX] [--not-message REGEX]
  check_signature.py --expect-pass N RESULTS.xml... [--test NAME]
  check_signature.py --table RESULTS.xml... [--test NAME]

RESULTS.xml is an NUnit 3 results file written by Unity Test Framework 1.6 (-testResults).
--test NAME   substring of the test's full name (or a regex when it contains regex metacharacters). Required in
              check mode; every matching test-case is examined (parameterised tests).
--message RE  regex searched (case-insensitive, DOTALL) in the failure message.
--exception RE regex searched in the exception type: the text before " : " on the first message line
              (NUnit prints "System.NullReferenceException : ...") or the first word of the message.
--not-message RE  the failure message must NOT match (use it to exclude setup noise, e.g. "SetUp|Scene").
At least one of --message / --exception is expected; with neither, any failure counts as red but is flagged.

Check mode exit codes:
  0  RIGHT RED: a matching test FAILED and its failure matches the expected signature
  1  the test PASSED (did not reproduce)
  2  WRONG RED: it failed for a different reason (actual message printed), was skipped/ignored, or failed in
     SetUp/TearDown (a setup error is never a reproduction)
  3  usage error, unreadable XML, or no test-case matches --test
--expect-pass N: reads the given files in order; exit 0 only when at least N files were given and every one has
  the matching tests (all tests when --test is absent) run and pass; 1 when any run failed or ran nothing;
  3 on usage errors.
--table: prints one row per file (name, result, first failure line) and a FAIL RATE line; exit 0 if any file was
  readable, else 3. Used by repro_matrix.sh.
The last line of check mode is  RESULT: RIGHT_RED | PASSED | WRONG_RED | ERROR ...
Python 3 stdlib only.
"""
import os
import re
import sys
import xml.etree.ElementTree as ET


def usage(msg):
    print("usage error: " + msg, file=sys.stderr)
    return 3


def load_cases(path):
    root = ET.parse(path).getroot()
    return list(root.iter("test-case"))


def name_matches(case, pat):
    full = case.get("fullname") or case.get("name") or ""
    if re.search(r"[\\^$*+?()\[\]{}|]", pat):
        try:
            return re.search(pat, full) is not None
        except re.error:
            pass
    return pat in full


def failure_info(case):
    msg = (case.findtext("./failure/message") or "").strip()
    stack = (case.findtext("./failure/stack-trace") or "").strip()
    if not msg and case.get("result") != "Failed":
        msg = (case.findtext("./reason/message") or "").strip()
    return msg, stack


def exception_type(msg):
    first = msg.splitlines()[0] if msg else ""
    if " : " in first:
        return first.split(" : ", 1)[0].strip()
    m = re.match(r"([\w.]+(?:Exception|Error))\b", first)
    return m.group(1) if m else ""


def first_line(text):
    for ln in (text or "").splitlines():
        if ln.strip():
            return ln.strip()
    return ""


def parse_args(argv):
    o = {"files": [], "test": None, "message": None, "exception": None, "not_message": None,
         "expect_pass": None, "table": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--test", "--message", "--exception", "--not-message", "--expect-pass"):
            if i + 1 >= len(argv):
                raise ValueError(a + " needs a value")
            v = argv[i + 1]
            i += 1
            if a == "--expect-pass":
                o["expect_pass"] = int(v)
            else:
                o[a[2:].replace("-", "_")] = v
        elif a == "--table":
            o["table"] = True
        elif a.startswith("--"):
            raise ValueError("unknown option " + a)
        else:
            o["files"].append(a)
        i += 1
    return o


def cmd_check(o):
    if len(o["files"]) != 1:
        return usage("check mode takes exactly one RESULTS.xml")
    if not o["test"]:
        return usage("--test is required")
    try:
        cases = [c for c in load_cases(o["files"][0]) if name_matches(c, o["test"])]
        pats = {k: re.compile(o[k], re.I | re.S) for k in ("message", "exception", "not_message") if o[k]}
    except (OSError, ET.ParseError, re.error) as e:
        return usage("cannot use input: %s" % e)
    if not cases:
        print("RESULT: ERROR no test-case matches %r" % o["test"])
        return 3
    right, wrong, passed = [], [], []
    for c in cases:
        res = c.get("result")
        name = c.get("fullname") or c.get("name")
        if res == "Passed":
            passed.append(name)
            continue
        msg, _ = failure_info(c)
        if res != "Failed":
            wrong.append((name, "test did not run (result=%s) %s" % (res, first_line(msg))))
            continue
        site = c.get("site") or ""
        if site in ("SetUp", "TearDown") or c.get("label") == "Error":
            wrong.append((name, "failed in %s (label=%s), a setup error is not a reproduction: %s" % (site or "?", c.get("label"), first_line(msg))))
            continue
        why = None
        if "message" in pats and not pats["message"].search(msg):
            why = "message does not match /%s/" % o["message"]
        elif "exception" in pats and not pats["exception"].search(exception_type(msg)):
            why = "exception type %r does not match /%s/" % (exception_type(msg), o["exception"])
        elif "not_message" in pats and pats["not_message"].search(msg):
            why = "message matches the excluded pattern /%s/" % o["not_message"]
        if why:
            wrong.append((name, "%s; actual: %s" % (why, first_line(msg) or "(empty)")))
        else:
            right.append((name, first_line(msg)))
    if right:
        for n, m in right:
            print("RIGHT RED  %s :: %s" % (n, m))
        if not (pats.get("message") or pats.get("exception")):
            print("warning: no --message/--exception given, any failure was accepted")
        print("RESULT: RIGHT_RED %d/%d matching tests failed as expected" % (len(right), len(cases)))
        return 0
    if wrong:
        for n, why in wrong:
            print("WRONG RED  %s :: %s" % (n, why))
        print("RESULT: WRONG_RED %d test(s) failed for a different reason" % len(wrong))
        return 2
    print("PASSED  %s (did not reproduce)" % ", ".join(passed))
    print("RESULT: PASSED %d test(s) passed, nothing reproduced" % len(passed))
    return 1


def cmd_expect_pass(o):
    n = o["expect_pass"]
    if n < 1:
        return usage("--expect-pass N needs N >= 1")
    if len(o["files"]) < n:
        print("RESULT: ERROR need %d result files, got %d" % (n, len(o["files"])))
        return 3
    bad = []
    for f in o["files"]:
        try:
            cases = [c for c in load_cases(f) if not o["test"] or name_matches(c, o["test"])]
        except (OSError, ET.ParseError) as e:
            bad.append("%s: unreadable (%s)" % (f, e))
            continue
        if not cases:
            bad.append("%s: no matching test ran" % f)
        for c in cases:
            if c.get("result") != "Passed":
                bad.append("%s: %s %s :: %s" % (f, c.get("result"), c.get("fullname") or c.get("name"), first_line(failure_info(c)[0])))
    if bad:
        for b in bad:
            print("NOT PASSING  " + b)
        print("RESULT: FAIL %d of %d runs did not pass" % (len(bad), len(o["files"])))
        return 1
    print("RESULT: OK %d consecutive passes" % len(o["files"]))
    return 0


def cmd_table(o):
    if not o["files"]:
        return usage("--table needs result files")
    rows = []
    for f in o["files"]:
        label = os.path.splitext(os.path.basename(f))[0]
        try:
            cases = [c for c in load_cases(f) if not o["test"] or name_matches(c, o["test"])]
        except (OSError, ET.ParseError):
            rows.append((label, "no-result", ""))
            continue
        if not cases:
            rows.append((label, "no-test", ""))
            continue
        failed = [c for c in cases if c.get("result") == "Failed"]
        if failed:
            rows.append((label, "RED", first_line(failure_info(failed[0])[0])))
        elif all(c.get("result") == "Passed" for c in cases):
            rows.append((label, "green", ""))
        else:
            rows.append((label, "skipped", ""))
    w = max(len(r[0]) for r in rows + [("run", "", "")])
    print("%-*s  %-9s %s" % (w, "run", "result", "first failure line"))
    for l, r, m in rows:
        print("%-*s  %-9s %s" % (w, l, r, m[:140]))
    ran = [r for r in rows if r[1] in ("RED", "green")]
    red = sum(1 for r in rows if r[1] == "RED")
    print("FAIL RATE: %d/%d" % (red, len(ran)))
    return 0 if ran or any(r[1] != "no-result" for r in rows) else 3


def main(argv):
    if len(argv) < 2 or "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0 if len(argv) >= 2 else 3
    try:
        o = parse_args(argv[1:])
    except ValueError as e:
        return usage(str(e))
    if o["table"]:
        return cmd_table(o)
    if o["expect_pass"] is not None:
        return cmd_expect_pass(o)
    return cmd_check(o)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
