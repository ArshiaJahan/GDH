"""Sokoban: push boxes onto goals. Moves are single steps U/D/L/R (a push is a step into a box).

Legend (default): # wall, ' ' floor, . goal, $ box, * box on goal, @ player, + player on goal.
State: (player_cell, sorted tuple of box cells). Cell = row * width + col.
Pruning: simple dead squares (a box there can never reach any goal). Frozen-box deadlocks
are not detected; they just show up in dead_state_ratio.
"""
from ._common import DIR_ORDER, DIRS, level_rows, legend_for

NAME = "sokoban"
DEFAULT_LEGEND = {"#": "wall", " ": "floor", "-": "floor", "_": "floor", ".": "goal", "$": "box",
                  "*": "box_goal", "@": "player", "+": "player_goal"}

_W = _H = 0
_WALL = frozenset()
_GOALS = frozenset()
_DEAD = frozenset()
_DELTA = {}


def parse(level):
    global _W, _H, _WALL, _GOALS, _DEAD, _DELTA
    rows = level_rows(level)
    legend = legend_for(level, DEFAULT_LEGEND)
    _H, _W = len(rows), len(rows[0])
    walls, goals, boxes, player = set(), set(), [], None
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            role = legend.get(ch)
            if role is None:
                raise ValueError("unknown character %r at row %d col %d" % (ch, r, c))
            i = r * _W + c
            if role == "wall":
                walls.add(i)
            if role in ("goal", "box_goal", "player_goal"):
                goals.add(i)
            if role in ("box", "box_goal"):
                boxes.append(i)
            if role in ("player", "player_goal"):
                if player is not None:
                    raise ValueError("more than one player")
                player = i
    if player is None:
        raise ValueError("no player (@)")
    if len(boxes) != len(goals):
        raise ValueError("boxes (%d) and goals (%d) differ" % (len(boxes), len(goals)))
    _WALL, _GOALS = frozenset(walls), frozenset(goals)
    _DELTA = {d: dr * _W + dc for d, (dr, dc) in DIRS.items()}
    _DEAD = _dead_squares()
    return (player, tuple(sorted(boxes)))


def _step(cell, d):
    """Neighbour of cell in direction d, or None when it leaves the grid."""
    dr, dc = DIRS[d]
    r, c = divmod(cell, _W)
    r, c = r + dr, c + dc
    if 0 <= r < _H and 0 <= c < _W:
        return r * _W + c
    return None


def _dead_squares():
    """Cells from which a lone box cannot be pushed to any goal (reverse BFS from the goals)."""
    alive = set(_GOALS)
    stack = list(_GOALS)
    while stack:
        e = stack.pop()
        for d in DIR_ORDER:
            back = _step(e, _opp(d))          # box came from here (pushed along d)
            if back is None or back in _WALL or back in alive:
                continue
            player_from = _step(back, _opp(d))  # pusher stood here
            if player_from is None or player_from in _WALL:
                continue
            alive.add(back)
            stack.append(back)
    return frozenset(i for i in range(_W * _H) if i not in _WALL and i not in alive)


def _opp(d):
    return {"U": "D", "D": "U", "L": "R", "R": "L"}[d]


def moves(state):
    return [d for d in DIR_ORDER if apply(state, d) is not None]


def apply(state, move):
    player, boxes = state
    n = _step(player, move)
    if n is None or n in _WALL:
        return None
    if n in boxes:
        b = _step(n, move)
        if b is None or b in _WALL or b in boxes:
            return None
        boxes = tuple(sorted([x for x in boxes if x != n] + [b]))
    return (n, boxes)


def is_goal(state):
    return all(b in _GOALS for b in state[1])


def prune(state):
    return any(b in _DEAD for b in state[1])


def heuristic(state):
    gl = [(g // _W, g % _W) for g in _GOALS]
    total = 0
    for b in state[1]:
        br, bc = divmod(b, _W)
        total += min(abs(br - gr) + abs(bc - gc) for gr, gc in gl)
    return total


def generate(rng, params):
    """Reverse play: boxes start on goals, then random pulls and walks scramble them.
    The result is solvable by construction (the scramble reversed)."""
    w, h = int(params.get("width", 6)), int(params.get("height", 6))
    nbox = int(params.get("boxes", 2))
    dens = float(params.get("walls", 0.1))
    steps = int(params.get("steps", 60))
    W, H = w + 2, h + 2
    wall = {(r, c) for r in range(H) for c in range(W) if r in (0, H - 1) or c in (0, W - 1)}
    for r in range(1, H - 1):
        for c in range(1, W - 1):
            if rng.random() < dens:
                wall.add((r, c))
    floor = sorted((r, c) for r in range(H) for c in range(W) if (r, c) not in wall)
    if len(floor) < nbox + 1:
        return None
    # keep the connected component of a random floor cell
    start = rng.choice(floor)
    comp, stack = {start}, [start]
    while stack:
        r, c = stack.pop()
        for dr, dc in DIRS.values():
            n = (r + dr, c + dc)
            if n not in wall and n not in comp:
                comp.add(n)
                stack.append(n)
    floor = sorted(comp)
    if len(floor) < nbox + 2:
        return None
    wall = {(r, c) for r in range(H) for c in range(W) if (r, c) not in comp}
    goals = rng.sample(floor, nbox)
    boxes = set(goals)
    player = rng.choice([f for f in floor if f not in boxes])
    for _ in range(steps):
        opts = []
        for dr, dc in DIRS.values():
            ahead = (player[0] + dr, player[1] + dc)
            behind = (player[0] - dr, player[1] - dc)
            if ahead in boxes and behind in comp and behind not in boxes:
                opts.extend([("pull", (dr, dc))] * 3)
            if ahead in comp and ahead not in boxes:
                opts.append(("walk", (dr, dc)))
        if not opts:
            break
        kind, (dr, dc) = rng.choice(opts)
        if kind == "walk":
            player = (player[0] + dr, player[1] + dc)
        else:
            boxes.discard((player[0] + dr, player[1] + dc))
            boxes.add(player)
            player = (player[0] - dr, player[1] - dc)
    if boxes == set(goals):
        return None
    rows = []
    for r in range(H):
        line = ""
        for c in range(W):
            p = (r, c)
            if p in wall:
                line += "#"
            elif p == player:
                line += "+" if p in goals else "@"
            elif p in boxes:
                line += "*" if p in goals else "$"
            else:
                line += "." if p in goals else " "
        rows.append(line)
    return {"rows": rows}
