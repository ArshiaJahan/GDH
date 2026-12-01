"""Lights Out: pressing a cell toggles it and its orthogonal neighbours; goal = all off.

Legend: 0 or . = off, 1 or * = on. meta.wrap = true makes the board a torus.
Moves are named "row,col" (0-based). Presses commute, so the search only presses cells in
increasing index order: ONE move sequence per press SET, and solution counts are counts of
press sets. State: (bit mask of lit cells, index of the last press).
solve_direct() solves over GF(2) by Gaussian elimination (exact for any board up to ~25 free
variables), so 5x5 and bigger boards do not need a search.
"""
from ._common import bit_count, level_rows, meta

NAME = "lights_out"
_ON, _OFF = set("1*"), set("0.")

_W = _H = 0
_MASK = []
_NAMES = []


def _build(h, w, wrap):
    global _W, _H, _MASK, _NAMES
    _H, _W = h, w
    _MASK, _NAMES = [], []
    for r in range(h):
        for c in range(w):
            m = 0
            for dr, dc in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                rr, cc = r + dr, c + dc
                if wrap:
                    rr, cc = rr % h, cc % w
                if 0 <= rr < h and 0 <= cc < w:
                    m |= 1 << (rr * w + cc)
            _MASK.append(m)
            _NAMES.append("%d,%d" % (r, c))


def _bits(level):
    rows = level_rows(level)
    _build(len(rows), len(rows[0]), bool(meta(level, "wrap", False)))
    bits = 0
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            if ch in _ON:
                bits |= 1 << (r * _W + c)
            elif ch not in _OFF:
                raise ValueError("unknown character %r at row %d col %d" % (ch, r, c))
    return bits


def parse(level):
    return (_bits(level), -1)


def moves(state):
    return _NAMES[state[1] + 1:]


def apply(state, move):
    idx = _NAMES.index(move)
    if idx <= state[1]:
        return None
    return (state[0] ^ _MASK[idx], idx)


def is_goal(state):
    return state[0] == 0


def heuristic(state):
    return (bit_count(state[0]) + 4) // 5


def solve_direct(level, max_free=22):
    """Exact min presses, press-set count and one optimal solution via GF(2) elimination."""
    bits = _bits(level)
    n = _W * _H
    # equation i: sum_j [cell i is toggled by press j] x_j = lit_i ; augmented bit n
    eqs = []
    for i in range(n):
        row = 0
        for j in range(n):
            if _MASK[j] >> i & 1:
                row |= 1 << j
        if bits >> i & 1:
            row |= 1 << n
        eqs.append(row)
    pivots, r = [], 0
    for col in range(n):
        p = next((k for k in range(r, n) if eqs[k] >> col & 1), None)
        if p is None:
            continue
        eqs[r], eqs[p] = eqs[p], eqs[r]
        for k in range(n):
            if k != r and eqs[k] >> col & 1:
                eqs[k] ^= eqs[r]
        pivots.append(col)
        r += 1
    if any(eqs[k] == 1 << n for k in range(r, n)):
        return {"solvable": "no", "min_moves": None, "solutions": 0, "solution": None, "states_explored": 1}
    free = [c for c in range(n) if c not in pivots]
    if len(free) > max_free:
        return None
    base = 0
    for k, col in enumerate(pivots):
        if eqs[k] >> n & 1:
            base |= 1 << col
    basis = []
    for f in free:
        v = 1 << f
        for k, col in enumerate(pivots):
            if eqs[k] >> f & 1:
                v |= 1 << col
        basis.append(v)
    best, count, best_x = None, 0, 0
    for combo in range(1 << len(basis)):
        x = base
        for b in range(len(basis)):
            if combo >> b & 1:
                x ^= basis[b]
        w = bit_count(x)
        if best is None or w < best:
            best, count, best_x = w, 1, x
        elif w == best:
            count += 1
    sol = [_NAMES[j] for j in range(n) if best_x >> j & 1]
    return {"solvable": "yes", "min_moves": best, "solutions": count, "solution": sol,
            "states_explored": 1 << len(basis)}


def generate(rng, params):
    w, h = int(params.get("width", 4)), int(params.get("height", 4))
    k = int(params.get("presses", 5))
    wrap = bool(int(params.get("wrap", 0)))
    _build(h, w, wrap)
    bits = 0
    for j in rng.sample(range(w * h), min(k, w * h)):
        bits ^= _MASK[j]
    rows = ["".join("1" if bits >> (r * w + c) & 1 else "0" for c in range(w)) for r in range(h)]
    lvl = {"rows": rows}
    if wrap:
        lvl["meta"] = {"wrap": True}
    return lvl
