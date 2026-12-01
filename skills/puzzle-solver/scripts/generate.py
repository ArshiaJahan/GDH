#!/usr/bin/env python3
"""Generate puzzle levels, seeded, filtered by solved min_moves and uniqueness (stdlib only).

  generate.py --rules sokoban --count 5 --seed 7 --min-moves 8 --max-moves 40 [--unique]
              [--param width=6 --param boxes=2 ...] [--out levels.json]

Each rules module may define generate(rng, params) -> level dict (or None to retry):
  sokoban     reverse play: boxes start on the goals and are PULLED/walked around at random, so the
              result is solvable by construction; the solver then measures the real min_moves.
  others      random layout (lights_out: random presses from all-off); the solver decides
              solvability, so unsolvable draws are simply rejected.
Same seed + same arguments -> identical output file. Exit 0 if --count levels were produced,
1 if fewer (attempt budget exhausted), 3 usage error.
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solver  # noqa: E402


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise solver.Usage(message)


def parse_params(items):
    params = {}
    for it in items or []:
        if "=" not in it:
            raise solver.Usage("--param needs key=value, got %r" % it)
        k, v = it.split("=", 1)
        params[k.strip()] = v.strip()
    return params


def generate(rules, count, seed, min_moves, max_moves, unique, params, max_attempts,
             max_states=100000, timeout=5.0, name="gen"):
    gen = getattr(rules, "generate", None)
    if gen is None:
        raise solver.Usage("rules module has no generate(rng, params)")
    rng = random.Random(seed)
    levels, seen, attempts = [], set(), 0
    while len(levels) < count and attempts < max_attempts:
        attempts += 1
        lvl = gen(rng, params)
        if not lvl:
            continue
        key = json.dumps(lvl, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        lvl = dict(lvl)
        lvl["id"] = "%s-%d-%d" % (name, seed, len(levels) + 1)
        r = solver.solve_level(rules, lvl, "auto", max_states, timeout, 50)
        if r["solvable"] != "yes":
            continue
        mm = r["min_moves"]
        if mm < min_moves or (max_moves is not None and mm > max_moves):
            continue
        if unique and r.get("solutions") != 1:
            continue
        lvl["meta"] = dict(lvl.get("meta") or {}, min_moves=mm, solutions=r["solutions"], seed=seed,
                           difficulty=r["difficulty"])
        levels.append(lvl)
    return levels, attempts


def main(argv=None):
    ap = Parser(prog="generate.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", required=True)
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-moves", type=int, default=1)
    ap.add_argument("--max-moves", type=int, default=None)
    ap.add_argument("--unique", action="store_true", help="keep only levels with exactly one optimal solution")
    ap.add_argument("--param", action="append", help="generator parameter key=value (repeatable)")
    ap.add_argument("--max-attempts", type=int, default=2000)
    ap.add_argument("--max-states", type=int, default=100000)
    ap.add_argument("--timeout", type=float, default=5.0, help="seconds per candidate")
    ap.add_argument("--out", help="levels JSON to write (default: stdout)")
    try:
        a = ap.parse_args(argv)
        if a.count < 1:
            raise solver.Usage("--count must be >= 1")
        if a.max_moves is not None and a.max_moves < a.min_moves:
            raise solver.Usage("--max-moves is below --min-moves")
        rules = solver.load_rules(a.rules)
        params = parse_params(a.param)
        levels, attempts = generate(rules, a.count, a.seed, a.min_moves, a.max_moves, a.unique, params,
                                    a.max_attempts, a.max_states, a.timeout,
                                    os.path.splitext(os.path.basename(a.rules))[0])
    except solver.Usage as e:
        print("generate.py: %s" % e, file=sys.stderr)
        return 3
    doc = {"format": "puzzle-levels/1", "game": getattr(rules, "NAME", a.rules), "levels": levels}
    text = json.dumps(doc, indent=1)
    if a.out:
        parent = os.path.dirname(a.out)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    print("generated %d/%d levels in %d attempts (seed %d)" % (len(levels), a.count, attempts, a.seed),
          file=sys.stderr)
    return 0 if len(levels) == a.count else 1


if __name__ == "__main__":
    sys.exit(main())
