---
name: puzzle-solver
description: Proves discrete puzzles solvable, counts their solutions, scores difficulty and generates new levels, then proves the game's real rules agree with the solver. Bundled stdlib-Python solver (BFS, A*, IDA*, symmetry hook, honest "unknown" on limits) with rules for sokoban, ice sliding, lights-out and keys-and-doors, a seeded level generator, and a Unity PlayMode parity test that replays solver solutions through the game's own input path. Use when asked "is this level solvable", "how many solutions", "minimum moves", "is the puzzle too easy or hard", "generate levels", "check my sokoban/grid/lights-out/key-door puzzle", or "does the game match the solver".
index-hint: "Puzzle levels: solvable?, min moves, unique solution, difficulty, generate levels (sokoban, sliding, keys)."
requires: unity-project
---

# puzzle-solver  ("Puzzle Me This")

Turn "I think this level is solvable" into a table: solvable yes/no/unknown, minimum moves, number of optimal solutions, difficulty, and a replay in the real game.

Pinned: Unity 6000.3.21f1, Test Framework 1.6.0. Python 3.11+, stdlib only. `<skills>` = the folder holding these skills.

## When to use / not to use
- Use for discrete, turn-based puzzles with a finite state space: push, slide, toggle, key and door grids, or any game you can express as `moves/apply/is_goal`.
- Not for puzzle DESIGN (what makes a good puzzle, teaching order): game-designer. Not for tuning difficulty curves across a whole game: balance-pass. Not for real-time or physics puzzles: play-verify (scripted play) and scenario-kit (deterministic input). Compile errors first: compile-fix-loop. Headless Unity runs: headless-ops. Frame-exact replay of a recorded session: replay.
- The parity test builds on scenario-kit (`Harness.Scenario`, `ScenarioLog`).

## Inputs
- The levels, in any form you can export (see references/level-format.md), or a request to generate some.
- Which game rules apply (a bundled one, or the user's own: 4 small functions).
- For parity: how the game takes input (the entry point a player's input reaches).

## One-time setup in the game project
1. scenario-kit installed at `Assets/Harness/Scenario/` (copy `<skills>/scenario-kit/templates/Harness.Scenario/`).
2. Copy `<skills>/puzzle-solver/templates/Harness.Puzzle/` to `Assets/Harness/Puzzle/`. Delete `Runtime/`, `Levels/` and the sample adapter once the real game is wired in (Procedure 8). Run compile-fix-loop. `Runtime/` (`Harness.Puzzle.Sample`) is a test-only sample game (asmdef `defineConstraints: ["UNITY_INCLUDE_TESTS"]`, so it never ships in a player build); your real game replaces it.
3. If `IPuzzleInput` is mapped to the real game, the parity test asmdef `Harness.Puzzle.Tests` must reference the user's game asmdef (replace its `Harness.Puzzle.Sample` reference).

## Procedure
1. **Export levels** to the neutral JSON (`references/level-format.md`): one object per level with `id` and `rows`. Keep the export script or editor menu in the project so it can be rerun.
2. **Pick or write the rules.** Bundled: `sokoban`, `sliding`, `lights_out`, `keys_doors` (read the module docstring for legend and exact rules: they must match the game). Custom: copy `scripts/rules/_template.py` and implement `parse`, `moves`, `apply`, `is_goal` (add `heuristic`, `prune`, `canonical` if you can). Where the game's rules differ from a bundled module, write your own adapter, not an approximation.
3. **Solve.** `python3 <skills>/puzzle-solver/scripts/solver.py solve levels.json --rules sokoban --json Logs/harness/puzzle/results.json`. Exit 0 = all solvable, 1 = some no/unknown, 3 = usage or bad level. Read `unknown` as "not proven": raise `--max-states`/`--timeout`, try `--algo idastar`, or add `prune`/`canonical`. Never report `unknown` as unsolvable or solvable.
4. **Negative control (mandatory).** Make a deliberately broken copy of one level (box in a corner, sealed exit, door without key, unsolvable lit pattern) and run `solver.py solve broken.json --rules ... --expect-unsolvable`; it must exit 0. If the broken level comes back solvable the rules module is wrong or vacuous: stop and fix it before trusting any other result.
5. **Read the numbers.** `solutions` = distinct optimal move sequences (capped by `--count-cap`; `>=` marks a lower bound). 1 means a single intended path; very large means the level is loose. `dead_state_ratio` (only when the whole space fits `--analyze-states`) is the share of reachable states from which the goal is unreachable: high = punishing, 0 = impossible to get stuck. `difficulty = log2(states_explored + 1) * sqrt(min_moves)` is a HEURISTIC for ordering levels of one game, not an absolute scale.
6. **Generate more** (optional): `python3 <skills>/puzzle-solver/scripts/generate.py --rules sokoban --count 10 --seed 7 --min-moves 8 --max-moves 40 --unique --param boxes=2 --out levels.json`. Same seed gives the same file. Solve the output again with step 3.
7. **Hints and solutions.** The results JSON holds `solution` (move list) per level. Write the first move or two as hints and the full list as the solution file the game ships or the tests replay. Order levels by `difficulty` and flag spikes to game-designer or balance-pass.
8. **Parity test in Unity.** Write the results JSON into `Assets/Harness/Puzzle/Tests/Solutions/`. Replace `Tests/SampleSokobanInput.cs` with an `IPuzzleInput` for the real game (Load builds the level, Send uses the real input path, Settle waits, MovesAccepted, IsWon). Change `CreateInput()` in `PuzzleParityTest.cs`, fix the asmdef reference, then run PlayMode (`headless-ops` `unity.sh test playmode`, or MCP `run_tests`). A failing level means solver and game rules disagree: fix whichever is wrong, then rerun steps 3 to 8.
9. **Report** a table: `id | solvable | min_moves | solutions | difficulty`, plus the negative-control result, parity result, and every `unknown`.

## Rules
- A solver answer is only as good as its rules module: no result is final until the parity test (step 8) is green for that level.
- State limits report `unknown`; never turn a limit into `no`.
- Solution counts are counts of move sequences (lights_out: press sets; with a `canonical` hook: symmetry classes).
- Pruning must never remove a winnable state. Use `--no-prune` to cross-check a suspect `prune`.
- Keep results under `Logs/harness/puzzle/` (git-ignored); commit the level and solution files the game needs.

## Failure handling
- `unknown` on a level: see step 3; if still unknown, say so in the report and do not ship it as verified.
- Solver says unsolvable but the designer says it is solvable: replay the designer's moves through the parity test; the first rejected move shows the rule mismatch.
- Parity test fails at move N: print the game state there and compare with `rules.apply`; check legend characters and which cell stops a slide first.
- Unity will not compile: compile-fix-loop. JSON parse errors in the test: `JsonUtility` needs plain fields, no `null` for value types (keep the declared `Entry` fields).

## References
- references/level-format.md: read when exporting levels from ScriptableObjects, tilemaps or JSON, or adding a legend.
- scripts/rules/_template.py: read when writing a custom rules adapter (also lists the optional hooks).
- scripts/solver.py docstring: read for algorithm choice, limits and the difficulty formula.

## Verify
- `solver.py solve levels.json --rules <r>` exits 0 (or every `unknown`/`no` is explained in the report) and the negative control with `--expect-unsolvable` exits 0.
- PlayMode: `PuzzleParityTest.SolverSolutionWinsInGame` passes for every solvable level, and the log has one `[PUZZLE] level=<id> solved=1 moves=<n>` line each (check with `scenario_report.py check scenario.log --expect "count(PUZZLE[solved=1]) == <N>"`), where `<N>` is the number of levels with `solvable == "yes"` in the solver results JSON (`Logs/harness/puzzle/results.json`; count them, e.g. `python3 -c "import json;print(sum(l['solvable']=='yes' for l in json.load(open('results.json'))['levels']))"`). `>=1` would pass with a single level solved.
