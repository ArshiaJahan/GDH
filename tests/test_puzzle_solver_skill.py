"""Tests for skills/puzzle-solver: rules modules, solver limits, generator, CLI."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "puzzle-solver"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import solver  # noqa: E402
import generate  # noqa: E402


def solve(rules_name, rows, meta=None, **kw):
    rules = solver.load_rules(rules_name)
    level = {"id": "t", "rows": rows}
    if meta:
        level["meta"] = meta
    return solver.solve_level(rules, level, **kw)


def run(script, *args):
    p = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def write_levels(path, rows_list, game=None):
    levels = [{"id": "L%d" % i, "rows": r} for i, r in enumerate(rows_list, 1)]
    path.write_text(json.dumps({"game": game, "levels": levels}))
    return path


# ------------------------------------------------------------------ sokoban
def test_sokoban_known_min_moves():
    assert solve("sokoban", ["#####", "#@$.#", "#####"])["min_moves"] == 1
    r = solve("sokoban", ["########", "#@ $  .#", "########"])
    assert (r["solvable"], r["min_moves"], r["solutions"]) == ("yes", 4, 1)
    assert r["solution"] == ["R", "R", "R", "R"] and r["path_verified"] is True


def test_sokoban_unsolvable_corner_box():
    r = solve("sokoban", ["#####", "#$@ #", "#  .#", "#####"])
    assert r["solvable"] == "no" and r["min_moves"] is None and r["solution"] is None


def test_sokoban_dead_square_pruning_and_dead_ratio():
    rows = ["#######", "#     #", "# @$ .#", "#     #", "#######"]
    pruned = solve("sokoban", rows)
    raw = solve("sokoban", rows, use_prune=False)
    assert pruned["min_moves"] == raw["min_moves"] == 2
    assert pruned["pruned"] > 0 and raw["pruned"] == 0
    assert raw["space_size"] > pruned["space_size"]
    assert 0 < raw["dead_state_ratio"] < 1
    assert pruned["dead_state_ratio"] < raw["dead_state_ratio"]


def test_sokoban_bad_level_is_error_not_crash():
    r = solve("sokoban", ["####", "#@$#", "####"])          # box without goal
    assert r["solvable"] == "error" and "differ" in r["error"]


# ------------------------------------------------------------------ sliding
def test_sliding_two_optimal_solutions_and_path():
    r = solve("sliding", ["#####", "#@..#", "#..E#", "#####"])
    assert (r["solvable"], r["min_moves"], r["solutions"]) == ("yes", 2, 2)
    assert r["solution"] in (["R", "D"], ["D", "R"]) and r["path_verified"]


def test_sliding_unsolvable_sealed_exit_and_pit():
    assert solve("sliding", ["######", "#@ #E#", "######"])["solvable"] == "no"
    assert solve("sliding", ["#####", "#@XE#", "#####"])["solvable"] == "no"


def test_sliding_stars_must_be_collected():
    # exit reachable in 1 slide, but the star is off that line: needs more moves
    r = solve("sliding", ["#####", "#@.E#", "#*..#", "#####"])
    assert r["solvable"] == "yes" and r["min_moves"] > 1


# ------------------------------------------------------------------ lights out
def test_lights_out_known_and_direct_matches_bfs():
    plus = ["010", "111", "010"]
    assert solve("lights_out", plus)["min_moves"] == 1
    for rows in (["111", "111", "111"], ["101", "010", "101"], ["1000", "0100", "0010", "0001"]):
        d = solve("lights_out", rows, algo="direct")
        b = solve("lights_out", rows, algo="bfs")
        assert (d["solvable"], d["min_moves"], d["solutions"]) == (b["solvable"], b["min_moves"], b["solutions"])


def test_lights_out_5x5_unsolvable_and_solvable_direct():
    corner = ["10000", "00000", "00000", "00000", "00000"]
    assert solve("lights_out", corner)["solvable"] == "no"
    r = solve("lights_out", ["11111"] * 5)
    assert r["solvable"] == "yes" and r["path_verified"] and r["algo"] == "direct"


# ------------------------------------------------------------------ keys and doors
def test_keys_doors_basic_and_locked():
    r = solve("keys_doors", ["######", "#@aAE#", "######"])
    assert (r["solvable"], r["min_moves"]) == ("yes", 3)
    assert solve("keys_doors", ["#####", "#@AE#", "#####"])["solvable"] == "no"
    assert solve("keys_doors", ["######", "#@aAE#", "######"], meta={"consume": True})["min_moves"] == 3


def test_keys_doors_needs_detour_for_key():
    rows = ["#######", "#@ # E#", "# ##A##", "#a    #", "#######"]
    # key at bottom-left, door between: route must visit the key first
    r = solve("keys_doors", rows)
    assert r["solvable"] == "yes" and r["path_verified"]
    assert r["min_moves"] > abs(1 - 1) + 4


# ------------------------------------------------------------------ search machinery
OPEN_ROOM = ["#####", "# @ #", "#   #", "#  E#", "#####"]


def test_solution_count_and_cap():
    room = ["######", "#@   #", "#    #", "#    #", "#   E#", "######"]   # 3 right + 3 down
    r = solve("keys_doors", room)
    assert (r["min_moves"], r["solutions"], r["solutions_exact"]) == (6, 20, True)
    capped = solve("keys_doors", room, cap=5)
    assert capped["solutions"] == 5 and capped["solutions_exact"] is False


def test_max_states_gives_unknown_not_no():
    r = solve("sokoban", ["########", "#  .   #", "# $    #", "#   @  #", "#      #", "########"],
              max_states=5)
    assert r["solvable"] == "unknown" and r["reason"] == "max_states"
    assert r["min_moves"] is None and r["solution"] is None
    full = solve("sokoban", ["########", "#  .   #", "# $    #", "#   @  #", "#      #", "########"])
    assert full["solvable"] == "yes"


def test_timeout_gives_unknown():
    rules = solver.load_rules("sokoban")
    level = {"id": "t", "rows": ["#########", "#       #", "# $ $ $ #", "#   @   #", "#       #",
                                 "#  . . .#", "#########"]}
    r = solver.solve_level(rules, level, algo="bfs", timeout=1e-9, max_states=10 ** 7)
    assert r["solvable"] == "unknown" and r["reason"] == "timeout"


def test_astar_idastar_agree_with_bfs():
    cases = [("sokoban", ["######", "#@ $.#", "# $ .#", "######"]),
             ("sliding", ["#####", "#@..#", "#..E#", "#####"]),
             ("keys_doors", ["#######", "#@ # E#", "# ##A##", "#a    #", "#######"])]
    for name, rows in cases:
        b = solve(name, rows, algo="bfs")
        for algo in ("astar", "idastar"):
            r = solve(name, rows, algo=algo)
            assert r["solvable"] == "yes" and r["min_moves"] == b["min_moves"], (name, algo)
            assert r["path_verified"] and r["solutions"] is None


def test_canonical_hook_reduces_search(tmp_path):
    mod = tmp_path / "pairs.py"
    mod.write_text(
        "NAME='pairs'\n"
        "def parse(level): return (0, 0)\n"
        "def moves(s): return ['a', 'b']\n"
        "def apply(s, m):\n"
        "    a, b = s\n"
        "    n = (a + 1, b) if m == 'a' else (a, b + 1)\n"
        "    return n if max(n) <= 6 else None\n"
        "def is_goal(s): return s == (6, 6)\n"
        "def canonical(s): return tuple(sorted(s))\n")
    plain = tmp_path / "plain.py"
    plain.write_text(mod.read_text().replace("def canonical(s): return tuple(sorted(s))\n", ""))
    level = {"id": "x"}
    a = solver.solve_level(solver.load_rules(str(mod)), level)
    b = solver.solve_level(solver.load_rules(str(plain)), level)
    assert a["min_moves"] == b["min_moves"] == 12 and a["path_verified"]
    assert a["states_explored"] < b["states_explored"]


def test_template_module_works_via_path():
    rules = solver.load_rules(str(SCRIPTS / "rules" / "_template.py"))
    r = solver.solve_level(rules, {"id": "n", "meta": {"start": 1, "target": 10}})
    assert r["solvable"] == "yes" and r["min_moves"] == 4     # 1 -> 2 -> 4 -> 5 -> 10


# ------------------------------------------------------------------ generator
GEN = ["--rules", "sokoban", "--count", "3", "--seed", "11", "--min-moves", "6", "--max-moves", "40"]


def test_generate_is_deterministic_by_seed(tmp_path):
    a, b, c = (tmp_path / n for n in ("a.json", "b.json", "c.json"))
    assert run("generate.py", *GEN, "--out", a)[0] == 0
    assert run("generate.py", *GEN, "--out", b)[0] == 0
    assert a.read_text() == b.read_text()
    other = [x if x != "11" else "12" for x in GEN]
    assert run("generate.py", *other, "--out", c)[0] == 0
    assert a.read_text() != c.read_text()


@pytest.mark.parametrize("rules", ["sokoban", "sliding", "lights_out", "keys_doors"])
def test_generate_filters_min_moves_and_levels_solve(tmp_path, rules):
    out = tmp_path / "g.json"
    code, _, err = run("generate.py", "--rules", rules, "--count", "3", "--seed", "5",
                       "--min-moves", "4", "--max-moves", "30", "--out", out)
    assert code == 0, err
    levels = json.loads(out.read_text())["levels"]
    assert len(levels) == 3
    rl = solver.load_rules(rules)
    for lv in levels:
        r = solver.solve_level(rl, lv)
        assert r["solvable"] == "yes" and 4 <= r["min_moves"] <= 30
        assert r["min_moves"] == lv["meta"]["min_moves"]


def test_generate_unique_filter_and_shortfall_exit(tmp_path):
    out = tmp_path / "u.json"
    code, _, _ = run("generate.py", "--rules", "sokoban", "--count", "2", "--seed", "3", "--unique",
                     "--min-moves", "5", "--out", out)
    assert code == 0
    for lv in json.loads(out.read_text())["levels"]:
        assert lv["meta"]["solutions"] == 1
    code, _, _ = run("generate.py", "--rules", "sokoban", "--count", "2", "--seed", "3",
                     "--min-moves", "9999", "--max-attempts", "20", "--out", tmp_path / "none.json")
    assert code == 1
    assert run("generate.py", "--rules", "sokoban", "--count", "0")[0] == 3


# ------------------------------------------------------------------ CLI
CORNER = ["#####", "#$@ #", "#  .#", "#####"]
BIG = ["########", "#  .   #", "# $    #", "#   @  #", "#      #", "########"]


def test_cli_exit_codes(tmp_path):
    good = write_levels(tmp_path / "good.json", [["#####", "#@$.#", "#####"]])
    bad = write_levels(tmp_path / "bad.json", [CORNER])
    mixed = write_levels(tmp_path / "mixed.json", [["#####", "#@$.#", "#####"], CORNER])
    assert run("solver.py", "solve", good, "--rules", "sokoban")[0] == 0
    assert run("solver.py", "solve", bad, "--rules", "sokoban")[0] == 1
    assert run("solver.py", "solve", mixed, "--rules", "sokoban")[0] == 1
    assert run("solver.py", "solve", good, "--rules", "nope")[0] == 3
    assert run("solver.py", "solve", tmp_path / "missing.json", "--rules", "sokoban")[0] == 3
    assert run("solver.py", "solve")[0] == 3
    assert run("solver.py")[0] == 3
    notjson = tmp_path / "x.json"
    notjson.write_text("{")
    assert run("solver.py", "solve", notjson, "--rules", "sokoban")[0] == 3
    badlevel = write_levels(tmp_path / "bl.json", [["####", "#@$#", "####"]])
    assert run("solver.py", "solve", badlevel, "--rules", "sokoban")[0] == 3


def test_cli_unknown_exits_1_and_negative_control(tmp_path):
    big = write_levels(tmp_path / "big.json", [BIG])
    code, out, _ = run("solver.py", "solve", big, "--rules", "sokoban", "--max-states", "5")
    assert code == 1 and "unknown" in out
    broken = write_levels(tmp_path / "broken.json", [CORNER])
    assert run("solver.py", "solve", broken, "--rules", "sokoban", "--expect-unsolvable")[0] == 0
    assert run("solver.py", "solve", big, "--rules", "sokoban", "--max-states", "5", "--expect-unsolvable")[0] == 1


def test_cli_json_output_replays(tmp_path):
    lv = write_levels(tmp_path / "l.json", [["######", "#@ $.#", "# $ .#", "######"]])
    out = tmp_path / "res.json"
    code, stdout, _ = run("solver.py", "solve", lv, "--rules", "sokoban", "--json", out)
    assert code == 0 and stdout.strip().splitlines()[-1] == "RESULT: OK 1/1 solvable"
    doc = json.loads(out.read_text())
    assert doc["format"] == "puzzle-results/1"
    entry = doc["levels"][0]
    assert entry["rows"] and entry["solution"] and len(entry["solution"]) == entry["min_moves"]
    rl = solver.load_rules("sokoban")
    assert solver.replay(rl, {"rows": entry["rows"]}, entry["solution"])


def test_difficulty_formula():
    import math
    assert solver.difficulty(15, 4) == round(math.log2(16) * 2, 2)
    assert solver.difficulty(None, 4) is None


def test_solve_json_creates_missing_parent_dir(tmp_path):
    good = write_levels(tmp_path / "good.json", [["#####", "#@$.#", "#####"]])
    out = tmp_path / "no" / "such" / "results.json"
    code, _, _ = run("solver.py", "solve", good, "--rules", "sokoban", "--json", out)
    assert code == 0
    assert json.loads(out.read_text())["levels"]


def test_generate_out_creates_missing_parent_dir(tmp_path):
    out = tmp_path / "deep" / "dir" / "levels.json"
    code, _, _ = run("generate.py", "--rules", "sokoban", "--count", "1", "--seed", "5", "--out", out)
    assert code == 0
    assert out.exists()
