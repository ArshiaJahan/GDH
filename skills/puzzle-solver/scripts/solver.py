#!/usr/bin/env python3
"""Generic puzzle solver: solvability, min moves, solution count, difficulty (stdlib only).

  solver.py solve levels.json --rules sokoban [--json out.json] [--max-states N] [--timeout S]
            [--algo auto|bfs|astar|idastar|direct] [--count-cap N] [--analyze-states N]
            [--no-prune] [--expect-unsolvable]

Exit codes: 0 every level solvable (with --expect-unsolvable: every level proven unsolvable),
1 some level unsolvable or unknown, 3 usage error / unreadable file / bad level.

Per level: solvable = yes | no | unknown. "unknown" means a limit (--max-states, --timeout)
stopped the search before an answer; the solver never guesses.

Algorithms
  bfs     layered breadth-first search. Exact min moves, exact count of optimal move sequences
          (capped by --count-cap), and, when the whole space fits in --analyze-states, the
          dead-state ratio. Default for auto.
  astar   A* with the rules' heuristic (0 if absent). Exact min moves if the heuristic is
          admissible. No solution count.
  idastar IDA* (low memory, deep puzzles). Exact min moves, no count.
  direct  the rules module's solve_direct() (e.g. lights_out). auto uses it when present.

Difficulty score (HEURISTIC, only comparable within one game and one algorithm):
  difficulty = log2(states_explored + 1) * sqrt(min_moves)
states_explored = states discovered when the optimal depth was completed.
"""
import argparse
import heapq
import importlib
import importlib.util
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAT_RESULTS = "puzzle-results/1"


class Usage(Exception):
    pass


# ---------------------------------------------------------------- rules loading
def load_rules(spec):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    if spec.endswith(".py") or os.sep in spec:
        path = os.path.abspath(spec)
        if not os.path.isfile(path):
            raise Usage("rules file not found: %s" % spec)
        modspec = importlib.util.spec_from_file_location("custom_rules_%d" % abs(hash(path)), path)
        mod = importlib.util.module_from_spec(modspec)
        modspec.loader.exec_module(mod)
    else:
        try:
            mod = importlib.import_module("rules." + spec)
        except ImportError:
            names = sorted(f[:-3] for f in os.listdir(os.path.join(HERE, "rules"))
                           if f.endswith(".py") and not f.startswith("__"))
            raise Usage("unknown rules %r (available: %s)" % (spec, ", ".join(names)))
    for fn in ("parse", "moves", "apply", "is_goal"):
        if not callable(getattr(mod, fn, None)):
            raise Usage("rules module lacks %s()" % fn)
    return mod


# ---------------------------------------------------------------- search
class Limits:
    def __init__(self, max_states, timeout):
        self.max_states = max_states
        self.deadline = time.monotonic() + timeout if timeout else None
        self.reason = None

    def timed_out(self):
        if self.deadline is not None and time.monotonic() > self.deadline:
            self.reason = "timeout"
            return True
        return False


def _hooks(rules, use_prune):
    canon = getattr(rules, "canonical", None) or (lambda s: s)
    prune = getattr(rules, "prune", None) if use_prune else None
    return canon, prune


def bfs(rules, init, lim, cap, analyze_states, use_prune):
    canon, prune = _hooks(rules, use_prune)
    k0 = canon(init)
    # info[key] = [depth, sigma, parent_key, move, representative_state]
    info = {k0: [0, 1, None, None, init]}
    out = {"algo": "bfs", "pruned": 0}
    if prune and prune(init):
        out.update(solvable="no", states=1, space=1, dead_ratio=1.0, branching=0.0, pruned=1)
        return out
    if rules.is_goal(init):
        out.update(solvable="yes", min_moves=0, path=[], solutions=1, solutions_exact=True,
                   states=1, space=1, dead_ratio=0.0, branching=0.0)
        return out
    edges, track = [], True
    goal_keys_all = []
    expanded = branch_total = 0
    solved_at = None            # states discovered when goal layer finished
    first_goal = None
    frontier, depth = [k0], 0
    exhausted = False
    while True:
        if not frontier:
            exhausted = True
            break
        if solved_at is not None and (not track or len(info) > min(analyze_states, lim.max_states)):
            break                       # optimal layer is done; the full space does not fit
        nxt = []
        for k in frontier:
            expanded += 1
            if expanded % 512 == 0 and lim.timed_out():
                break
            s = info[k][4]
            ms = list(rules.moves(s))
            branch_total += len(ms)
            for m in ms:
                c = rules.apply(s, m)
                if c is None:
                    continue
                ck = canon(c)
                is_g = rules.is_goal(c)
                if prune and not is_g and prune(c):
                    out["pruned"] += 1
                    continue
                if track:
                    edges.append((k, ck))
                rec = info.get(ck)
                if rec is None:
                    if len(info) >= lim.max_states:
                        lim.reason = "max_states"
                        break
                    info[ck] = [depth + 1, info[k][1], k, m, c]
                    if is_g:
                        goal_keys_all.append(ck)
                        if first_goal is None:
                            first_goal = ck
                    else:
                        nxt.append(ck)
                elif rec[0] == depth + 1:
                    rec[1] = min(rec[1] + info[k][1], cap * 4)
            if lim.reason:
                break
        if lim.reason:
            break
        if track and len(info) > analyze_states:
            track, edges = False, []
        depth += 1
        if first_goal is not None and solved_at is None:
            solved_at = len(info)
        frontier = nxt
    out["states"] = len(info)
    out["branching"] = round(branch_total / expanded, 3) if expanded else 0.0
    if first_goal is not None:
        d = info[first_goal][0]
        path, k = [], first_goal
        while info[k][2] is not None:
            path.append(info[k][3])
            k = info[k][2]
        path.reverse()
        layer_done = solved_at is not None
        total = sum(info[g][1] for g in goal_keys_all if info[g][0] == d)
        out.update(solvable="yes", min_moves=d, path=path,
                   solutions=min(total, cap), solutions_exact=layer_done and total < cap,
                   solutions_capped=layer_done and total >= cap,
                   explored=solved_at if solved_at is not None else len(info))
    elif lim.reason:
        out.update(solvable="unknown", reason=lim.reason)
    else:
        out["solvable"] = "no"
    if exhausted and track and not lim.reason:
        out["space"] = len(info)
        rev = {}
        for a, b in edges:
            rev.setdefault(b, []).append(a)
        live, stack = set(goal_keys_all), list(goal_keys_all)
        while stack:
            for p in rev.get(stack.pop(), ()):
                if p not in live:
                    live.add(p)
                    stack.append(p)
        out["dead_ratio"] = round((len(info) - len(live)) / len(info), 4)
    return out


def astar(rules, init, lim, use_prune):
    canon, prune = _hooks(rules, use_prune)
    h = getattr(rules, "heuristic", None) or (lambda s: 0)
    out = {"algo": "astar", "pruned": 0}
    if prune and prune(init):
        out.update(solvable="no", states=1)
        return out
    k0 = canon(init)
    best = {k0: (0, None, None, init)}       # key -> (g, parent, move, state)
    heap, tick, expanded, branch_total = [(h(init), 0, 0, k0)], 0, 0, 0
    closed = set()
    while heap:
        f, _, g, k = heapq.heappop(heap)
        if best[k][0] != g or k in closed:
            continue
        s = best[k][3]
        if rules.is_goal(s):
            path = []
            while best[k][1] is not None:
                path.append(best[k][2])
                k = best[k][1]
            path.reverse()
            out.update(solvable="yes", min_moves=g, path=path, states=len(best), explored=len(best),
                       branching=round(branch_total / max(expanded, 1), 3))
            return out
        closed.add(k)
        expanded += 1
        if expanded % 512 == 0 and lim.timed_out():
            break
        ms = list(rules.moves(s))
        branch_total += len(ms)
        for m in ms:
            c = rules.apply(s, m)
            if c is None:
                continue
            if prune and not rules.is_goal(c) and prune(c):
                out["pruned"] += 1
                continue
            ck = canon(c)
            ng = g + 1
            rec = best.get(ck)
            if rec is None or ng < rec[0]:
                if rec is None and len(best) >= lim.max_states:
                    lim.reason = "max_states"
                    break
                best[ck] = (ng, k, m, c)
                closed.discard(ck)
                tick += 1
                heapq.heappush(heap, (ng + h(c), tick, ng, ck))
        if lim.reason:
            break
    out["states"] = len(best)
    out["branching"] = round(branch_total / max(expanded, 1), 3)
    if lim.reason:
        out.update(solvable="unknown", reason=lim.reason)
    else:
        out["solvable"] = "no"
    return out


def idastar(rules, init, lim, use_prune, max_depth=2000):
    canon, prune = _hooks(rules, use_prune)
    h = getattr(rules, "heuristic", None) or (lambda s: 0)
    sys.setrecursionlimit(max(sys.getrecursionlimit(), max_depth + 500))
    out = {"algo": "idastar", "pruned": 0}
    nodes = [0]
    FOUND = object()

    def dfs(s, g, bound, path, tt):
        f = g + h(s)
        if f > bound:
            return f
        if rules.is_goal(s):
            return FOUND
        nodes[0] += 1
        if nodes[0] % 512 == 0 and lim.timed_out():
            return None
        if nodes[0] > lim.max_states:
            lim.reason = "max_states"
            return None
        low = math.inf
        for m in rules.moves(s):
            c = rules.apply(s, m)
            if c is None:
                continue
            if prune and not rules.is_goal(c) and prune(c):
                out["pruned"] += 1
                continue
            ck = canon(c)
            if tt.get(ck, 1 << 60) <= g + 1:
                continue
            tt[ck] = g + 1
            path.append(m)
            r = dfs(c, g + 1, bound, path, tt)
            if r is FOUND:
                return FOUND
            path.pop()
            if r is None:
                return None
            low = min(low, r)
        return low

    if prune and prune(init):
        out.update(solvable="no", states=1)
        return out
    bound = h(init)
    while bound <= max_depth:
        path, tt = [], {canon(init): 0}
        r = dfs(init, 0, bound, path, tt)
        if r is FOUND:
            out.update(solvable="yes", min_moves=len(path), path=path, states=nodes[0], explored=nodes[0])
            return out
        if r is None:
            out.update(solvable="unknown", reason=lim.reason or "timeout", states=nodes[0])
            return out
        if r == math.inf:
            out.update(solvable="no", states=nodes[0])
            return out
        bound = r
    out.update(solvable="unknown", reason="max_depth", states=nodes[0])
    return out


def replay(rules, level, path):
    """Independent check: apply the path from a fresh parse and confirm the goal."""
    s = rules.parse(level)
    for m in path:
        s = rules.apply(s, m)
        if s is None:
            return False
    return bool(rules.is_goal(s))


def difficulty(explored, min_moves):
    if not explored or min_moves is None:
        return None
    return round(math.log2(explored + 1) * math.sqrt(max(min_moves, 0)), 2)


def solve_level(rules, level, algo="auto", max_states=200000, timeout=30.0, cap=1000,
                analyze_states=50000, use_prune=True):
    """Solve one level dict. Returns the per-level result dict (also what --json stores)."""
    res = {"id": str(level.get("id", "")), "rows": level.get("rows")}
    t0 = time.monotonic()
    direct = getattr(rules, "solve_direct", None)
    try:
        init = rules.parse(level)
    except Exception as e:                      # bad level, not a solver failure
        res.update(solvable="error", error="%s: %s" % (type(e).__name__, e))
        return res
    lim = Limits(max_states, timeout)
    raw = None
    if algo in ("auto", "direct") and direct is not None:
        raw = direct(level)
        if raw is not None:
            raw["algo"] = "direct"
            raw["solutions_exact"] = True
            raw["path"] = raw.pop("solution")
            raw["explored"] = raw.get("states_explored")
            raw["states"] = raw.get("states_explored")
    if raw is None:
        if algo == "direct":
            res.update(solvable="error", error="rules have no solve_direct() or it declined this level")
            return res
        if algo in ("auto", "bfs"):
            raw = bfs(rules, init, lim, cap, analyze_states, use_prune)
        elif algo == "astar":
            raw = astar(rules, init, lim, use_prune)
        else:
            raw = idastar(rules, init, lim, use_prune)
    mm = raw.get("min_moves")
    res.update(
        solvable=raw["solvable"], min_moves=mm, algo=raw["algo"],
        solutions=raw.get("solutions"),
        solutions_exact=raw.get("solutions_exact"),
        states_explored=raw.get("explored", raw.get("states")),
        states_total=raw.get("states"),
        space_size=raw.get("space"),
        dead_state_ratio=raw.get("dead_ratio"),
        branching_factor=raw.get("branching"),
        pruned=raw.get("pruned", 0),
        difficulty=difficulty(raw.get("explored", raw.get("states")), mm) if raw["solvable"] == "yes" else None,
        solution=raw.get("path") if raw["solvable"] == "yes" else None,
        seconds=round(time.monotonic() - t0, 3),
    )
    if raw.get("reason"):
        res["reason"] = raw["reason"]
    if raw["solvable"] == "yes":
        res["path_verified"] = replay(rules, level, raw["path"])
    return res


# ---------------------------------------------------------------- CLI
def load_levels(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise Usage("cannot read %s: %s" % (path, e))
    if isinstance(data, list):
        data = {"levels": data}
    levels = data.get("levels")
    if not isinstance(levels, list) or not levels:
        raise Usage("%s has no 'levels' list" % path)
    out = []
    for i, lv in enumerate(levels):
        if not isinstance(lv, dict):
            raise Usage("level %d is not an object" % i)
        lv = dict(lv)
        lv.setdefault("id", str(i + 1))
        if "legend" not in lv and data.get("legend"):
            lv["legend"] = data["legend"]
        out.append(lv)
    return data, out


def fmt(v):
    return "-" if v is None else str(v)


def print_table(results):
    cols = ["id", "solvable", "min_moves", "solutions", "difficulty", "states"]
    rows = [cols]
    for r in results:
        sol = r.get("solutions")
        if sol is not None and r.get("solutions_exact") is False:
            sol = ">=%s" % sol
        rows.append([r["id"], r["solvable"], fmt(r.get("min_moves")), fmt(sol), fmt(r.get("difficulty")),
                     fmt(r.get("states_explored"))])
    widths = [max(len(str(row[i])) for row in rows) for i in range(len(cols))]
    for row in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def main(argv=None):
    ap = Parser(prog="solver.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sp = sub.add_parser("solve", help="solve every level in a levels JSON")
    sp.add_argument("levels")
    sp.add_argument("--rules", required=True, help="rules name (rules/<name>.py) or path to a .py adapter")
    sp.add_argument("--json", help="write full results (also usable as the solution file for the Unity parity test)")
    sp.add_argument("--max-states", type=int, default=200000)
    sp.add_argument("--timeout", type=float, default=30.0, help="seconds per level (0 = none)")
    sp.add_argument("--algo", choices=["auto", "bfs", "astar", "idastar", "direct"], default="auto")
    sp.add_argument("--count-cap", type=int, default=1000, help="stop counting optimal solutions here")
    sp.add_argument("--analyze-states", type=int, default=50000,
                    help="keep exploring past the solution up to this many states to get dead_state_ratio")
    sp.add_argument("--no-prune", action="store_true", help="ignore the rules' prune() dead-state hook")
    sp.add_argument("--expect-unsolvable", action="store_true",
                    help="negative control: exit 0 only if every level is proven unsolvable")
    try:
        args = ap.parse_args(argv)
        if args.cmd != "solve":
            raise Usage("usage: solver.py solve levels.json --rules NAME [options]")
        if args.max_states < 1 or args.count_cap < 1:
            raise Usage("--max-states and --count-cap must be >= 1")
        rules = load_rules(args.rules)
        data, levels = load_levels(args.levels)
    except Usage as e:
        print("solver.py: %s" % e, file=sys.stderr)
        return 3
    results = [solve_level(rules, lv, args.algo, args.max_states, args.timeout, args.count_cap,
                           args.analyze_states, not args.no_prune) for lv in levels]
    print_table(results)
    for r in results:
        if r["solvable"] == "error":
            print("level %s: %s" % (r["id"], r["error"]), file=sys.stderr)
        if r["solvable"] == "unknown":
            print("level %s: unknown (%s); raise --max-states/--timeout or use --algo idastar"
                  % (r["id"], r.get("reason")))
    if args.json:
        doc = {"format": FORMAT_RESULTS, "game": getattr(rules, "NAME", args.rules), "rules": args.rules,
               "levels": results}
        parent = os.path.dirname(args.json)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1)
    n = len(results)
    if any(r["solvable"] == "error" for r in results):
        print("RESULT: ERROR bad level(s)")
        return 3
    if args.expect_unsolvable:
        ok = sum(r["solvable"] == "no" for r in results)
        print("RESULT: %s %d/%d proven unsolvable" % ("OK" if ok == n else "FAIL", ok, n))
        return 0 if ok == n else 1
    ok = sum(r["solvable"] == "yes" for r in results)
    print("RESULT: %s %d/%d solvable" % ("OK" if ok == n else "FAIL", ok, n))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
