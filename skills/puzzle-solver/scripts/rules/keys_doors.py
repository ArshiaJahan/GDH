"""Grid with keys, doors and an exit.

Legend (default): # wall, ' ' or . floor, @ start, E exit, a-z key, A-Z door. Letters e/E are
reserved for the exit. Key x opens door X. Use ONE door per key letter.
meta.consume (default false): a key is used up when its door is opened. Otherwise keys stay.
Goal: stand on E. State: (cell, collected-keys mask, opened-doors mask). Moves: U D L R.
"""
from ._common import DIR_ORDER, DIRS, level_rows, legend_for, meta

NAME = "keys_doors"
DEFAULT_LEGEND = {"#": "wall", " ": "floor", ".": "floor", "@": "start", "E": "exit"}

_W = _H = 0
_WALL = frozenset()
_KEY = {}
_DOOR = {}
_EXIT = -1
_CONSUME = False
_DIST = {}


def parse(level):
    global _W, _H, _WALL, _KEY, _DOOR, _EXIT, _CONSUME, _DIST
    rows = level_rows(level)
    legend = legend_for(level, DEFAULT_LEGEND)
    _H, _W = len(rows), len(rows[0])
    _CONSUME = bool(meta(level, "consume", False))
    walls, keys, doors, start, ex = set(), {}, {}, None, None
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            role = legend.get(ch)
            i = r * _W + c
            if role is None and ch.isalpha() and ch not in "eE":
                role = "key" if ch.islower() else "door"
            if role is None:
                raise ValueError("unknown character %r at row %d col %d" % (ch, r, c))
            if role == "wall":
                walls.add(i)
            elif role == "start":
                start = i
            elif role == "exit":
                ex = i
            elif role == "key":
                keys[i] = ord(ch.lower()) - 97
            elif role == "door":
                doors[i] = ord(ch.lower()) - 97
    if start is None or ex is None:
        raise ValueError("level needs a start (@) and an exit (E)")
    _WALL, _KEY, _DOOR, _EXIT = frozenset(walls), keys, doors, ex
    _DIST = _distances()
    return (start, 0, 0)


def _distances():
    """Steps to the exit if doors were open: an admissible lower bound."""
    dist, frontier = {_EXIT: 0}, [_EXIT]
    while frontier:
        nxt = []
        for cell in frontier:
            r, c = divmod(cell, _W)
            for dr, dc in DIRS.values():
                rr, cc = r + dr, c + dc
                n = rr * _W + cc
                if 0 <= rr < _H and 0 <= cc < _W and n not in _WALL and n not in dist:
                    dist[n] = dist[cell] + 1
                    nxt.append(n)
        frontier = nxt
    return dist


def apply(state, move):
    pos, got, opened = state
    dr, dc = DIRS[move]
    r, c = divmod(pos, _W)
    rr, cc = r + dr, c + dc
    if not (0 <= rr < _H and 0 <= cc < _W):
        return None
    n = rr * _W + cc
    if n in _WALL:
        return None
    if n in _DOOR:
        bit = 1 << _DOOR[n]
        if not opened & bit:
            if not got & bit:
                return None
            if _CONSUME:
                opened |= bit
    if n in _KEY:
        got |= 1 << _KEY[n]
    return (n, got, opened)


def moves(state):
    return [d for d in DIR_ORDER if apply(state, d) is not None]


def is_goal(state):
    return state[0] == _EXIT


def heuristic(state):
    return _DIST.get(state[0], 0)


def generate(rng, params):
    w, h = int(params.get("width", 7)), int(params.get("height", 7))
    dens = float(params.get("walls", 0.25))
    nkeys = int(params.get("keys", 2))
    grid = [["#" if rng.random() < dens else "." for _ in range(w)] for _ in range(h)]
    free = [(r, c) for r in range(h) for c in range(w) if grid[r][c] == "."]
    if len(free) < 2 + 2 * nkeys:
        return None
    picks = rng.sample(free, 2 + 2 * nkeys)
    grid[picks[0][0]][picks[0][1]] = "@"
    grid[picks[1][0]][picks[1][1]] = "E"
    letters = [ch for ch in "abcdfghijklmnopqrstuvwxyz"][:nkeys]
    for k, ch in enumerate(letters):
        kr, kc = picks[2 + 2 * k]
        dr, dc = picks[3 + 2 * k]
        grid[kr][kc] = ch
        grid[dr][dc] = ch.upper()
    lvl = {"rows": ["".join(row) for row in grid]}
    if int(params.get("consume", 0)):
        lvl["meta"] = {"consume": True}
    return lvl
