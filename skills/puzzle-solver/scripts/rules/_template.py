"""Template for a custom rules adapter (and a tiny working example).

solver.py needs one module with these names:

    parse(level)         -> initial state. `level` is one entry of the levels JSON
                            (rows / legend / meta). The state must be HASHABLE
                            (tuple, int, str, frozenset...). Static data (walls,
                            sizes) goes in module globals set here; solver.py parses
                            one level at a time.
    moves(state)         -> iterable of move names (short strings, e.g. "U", "2,3").
                            The same strings are what the Unity IPuzzleInput adapter
                            receives, so keep them stable and documented.
    apply(state, move)   -> the new state, or None if the move is illegal.
    is_goal(state)       -> bool. Goal states are terminal for the search.

Optional (solver.py looks them up with getattr):

    NAME                 -> display name.
    heuristic(state)     -> admissible lower bound on remaining moves (A*, IDA*).
    canonical(state)     -> representative of the state's symmetry class. Only valid
                            if the symmetry maps legal play to legal play AND leaves
                            the goal set unchanged. Solution counts are then counts
                            of classes, not of raw move sequences.
    prune(state)         -> True if the state is provably dead (cannot reach a goal).
                            Must never be True for a state that can still win.
    solve_direct(level)  -> dict for puzzles with a closed-form solver (see
                            lights_out.py); skips the search.
    generate(rng, params)-> a random level dict (used by generate.py).

Example puzzle below: reach `target` from `start` using +1, *2 or -3 (min moves).
Level: {"id": "n1", "meta": {"start": 1, "target": 10, "limit": 40}}
"""

NAME = "number-walk"

_LIMIT = 100
_TARGET = 0


def parse(level):
    global _LIMIT, _TARGET
    m = level.get("meta") or {}
    if "start" not in m or "target" not in m:
        raise ValueError("number-walk needs meta.start and meta.target")
    _LIMIT = int(m.get("limit", 100))
    _TARGET = int(m["target"])
    return int(m["start"])


def moves(state):
    return ("+1", "x2", "-3")


def apply(state, move):
    new = state + 1 if move == "+1" else state * 2 if move == "x2" else state - 3
    if new < 0 or new > _LIMIT:
        return None
    return new


def is_goal(state):
    return state == _TARGET


def heuristic(state):
    return 0 if state == _TARGET else 1


def generate(rng, params):
    return {"meta": {"start": rng.randint(1, 5), "target": rng.randint(8, int(params.get("max_target", 60))),
                     "limit": 100}}
