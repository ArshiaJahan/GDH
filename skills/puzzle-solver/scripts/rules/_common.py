"""Shared helpers for rules modules (stdlib only)."""

DIRS = {"U": (-1, 0), "D": (1, 0), "L": (0, -1), "R": (0, 1)}
DIR_ORDER = ("U", "D", "L", "R")


def level_rows(level):
    """Return the grid of a level as a list of equal-width strings.

    Accepts level["rows"] (list of str) or level["grid"] (one string with newlines).
    Short rows are padded with '#' (out of bounds behaves like a wall).
    """
    rows = level.get("rows")
    if rows is None and isinstance(level.get("grid"), str):
        rows = level["grid"].split("\n")
    if not rows or not all(isinstance(r, str) for r in rows):
        raise ValueError("level needs 'rows': a non-empty list of strings")
    width = max(len(r) for r in rows)
    return [r.ljust(width, "#") for r in rows]


def legend_for(level, defaults):
    """Merge the level's legend (char -> role) over the game's defaults."""
    merged = dict(defaults)
    merged.update(level.get("legend") or {})
    return merged


def meta(level, key, default=None):
    return (level.get("meta") or {}).get(key, default)


def bit_count(x):
    return bin(x).count("1")
