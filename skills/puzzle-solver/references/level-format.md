# Neutral level format (puzzle-levels/1)

```json
{
  "format": "puzzle-levels/1",
  "game": "sokoban",
  "legend": { "#": "wall", ".": "goal" },
  "levels": [
    { "id": "1-01", "rows": ["#####", "#@$.#", "#####"], "meta": { "title": "First push" } }
  ]
}
```

- `levels[]` (required, non-empty). Each level: `id` (string, unique; defaults to its index), `rows` (list of equal-width strings; short rows are padded with `#`) or `grid` (one string with newlines), optional `legend`, optional `meta`.
- `legend` maps a character to a role. File-level legend applies to levels without their own; both override the rules module's defaults. Roles are defined by each rules module (see its docstring), e.g. sokoban: wall floor goal box box_goal player player_goal.
- `meta` is free for you, plus rule options the module documents (`consume` for keys_doors, `wrap` for lights_out). Non-grid puzzles can omit `rows` and put parameters in `meta` (see `scripts/rules/_template.py`).
- Bundled legends: sokoban `# space . $ * @ +`; sliding `# . @ E * X o`; lights_out `0 . 1 *`; keys_doors `# . @ E a-z (keys) A-Z (doors)`.
- Ids that are not strings are converted to strings. Unknown characters are a level error (solver exit 3), never silently floor.

## Results format (puzzle-results/1)

`solver.py --json` writes `{format, game, rules, levels:[{id, rows, solvable: "yes"|"no"|"unknown"|"error", min_moves, solutions, solutions_exact, states_explored, space_size, dead_state_ratio, branching_factor, difficulty, solution: [moves], path_verified, algo, seconds}]}`. The same file is the solution file read by `PuzzleParityTest`.

## Exporting from a Unity project

Write an editor script (menu item) that emits the JSON; keep it in the project.

- **ScriptableObject levels** holding a string grid or an int array: loop with `AssetDatabase.FindAssets("t:LevelData")`, map cells to characters via the legend, write with `JsonUtility`/`System.Text.StringBuilder` to `Logs/harness/puzzle/levels.json`.
- **Tilemaps**: `tilemap.cellBounds` loop, `GetTile(pos)` mapped to a character by tile asset name; rows run top to bottom, so iterate y from max to min. Merge several tilemaps (walls, objects) by priority.
- **Existing JSON/CSV/text levels**: convert with a small script; keep the original characters if a legend can describe them.
- Export what the game actually loads at runtime (after any procedural step), not the authoring source, or parity can pass on the wrong data.
- Check the export by round trip: print one exported level and compare with the scene by eye, and run the parity test (replaying solutions in the real game catches wrong mappings).
