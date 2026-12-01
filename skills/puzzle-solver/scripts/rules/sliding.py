"""Ice sliding: a move slides the player until something stops them.

Legend (default): # wall, ' ' or . ice, @ start, E exit, * star, X pit, o rough ground.
A slide stops before a wall or the grid edge, ON the exit, or ON rough ground. Sliding onto a
pit is a loss, so that move is illegal. Stars are collected when passed over.
Goal: standing on E with every star collected. A move that does not change position is illegal.
State: (cell, collected-stars bitmask). Moves: U D L R.
"""
from ._common import DIR_ORDER, DIRS, level_rows, legend_for

NAME = "sliding"
DEFAULT_LEGEND = {"#": "wall", " ": "ice", ".": "ice", "@": "start", "E": "exit", "*": "star",
                  "X": "pit", "o": "rough"}

_W = _H = 0
_WALL = frozenset()
_PIT = frozenset()
_STOP = frozenset()
_STAR = {}
_EXIT = -1
_ALL = 0


def parse(level):
    global _W, _H, _WALL, _PIT, _STOP, _STAR, _EXIT, _ALL
    rows = level_rows(level)
    legend = legend_for(level, DEFAULT_LEGEND)
    _H, _W = len(rows), len(rows[0])
    walls, pits, stop, stars, start, ex = set(), set(), set(), {}, None, None
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            role = legend.get(ch)
            if role is None:
                raise ValueError("unknown character %r at row %d col %d" % (ch, r, c))
            i = r * _W + c
            if role == "wall":
                walls.add(i)
            elif role == "pit":
                pits.add(i)
            elif role == "rough":
                stop.add(i)
            elif role == "star":
                stars[i] = 1 << len(stars)
            elif role == "start":
                start = i
            elif role == "exit":
                ex = i
    if start is None or ex is None:
        raise ValueError("level needs a start (@) and an exit (E)")
    _WALL, _PIT, _STAR, _EXIT = frozenset(walls), frozenset(pits), stars, ex
    _STOP = frozenset(stop | {ex})
    _ALL = (1 << len(stars)) - 1
    return (start, 0)


def _slide(state, d):
    pos, got = state
    dr, dc = DIRS[d]
    r, c = divmod(pos, _W)
    moved = False
    while True:
        nr, nc = r + dr, c + dc
        if not (0 <= nr < _H and 0 <= nc < _W):
            break
        n = nr * _W + nc
        if n in _WALL:
            break
        if n in _PIT:
            return None
        r, c, moved = nr, nc, True
        cell = r * _W + c
        got |= _STAR.get(cell, 0)
        if cell in _STOP:
            break
    if not moved:
        return None
    return (r * _W + c, got)


def moves(state):
    return [d for d in DIR_ORDER if _slide(state, d) is not None]


def apply(state, move):
    return _slide(state, move)


def is_goal(state):
    return state[0] == _EXIT and state[1] == _ALL


def generate(rng, params):
    w, h = int(params.get("width", 7)), int(params.get("height", 7))
    dens = float(params.get("walls", 0.2))
    nstar = int(params.get("stars", 0))
    npit = int(params.get("pits", 0))
    cells = [(r, c) for r in range(h) for c in range(w)]
    grid = [["#" if rng.random() < dens else "." for _ in range(w)] for _ in range(h)]
    free = [(r, c) for r, c in cells if grid[r][c] == "."]
    need = 2 + nstar + npit
    if len(free) < need:
        return None
    picks = rng.sample(free, need)
    grid[picks[0][0]][picks[0][1]] = "@"
    grid[picks[1][0]][picks[1][1]] = "E"
    for r, c in picks[2:2 + nstar]:
        grid[r][c] = "*"
    for r, c in picks[2 + nstar:]:
        grid[r][c] = "X"
    return {"rows": ["".join(row) for row in grid]}
