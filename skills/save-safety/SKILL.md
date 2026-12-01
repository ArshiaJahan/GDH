---
name: save-safety
description: Makes a Unity 6 (6000.3) game's save/load robust - versioned envelope with CRC32 checksum, step-by-step migrations, atomic temp-file-then-replace writes with a .bak, corruption recovery with a typed result (Ok, RecoveredFromBackup, Corrupt, Missing, TooNew), golden fixtures per released version, fuzz and interrupted-write tests - plus a static save_audit.py scan and a save_diff.py round-trip diff. Use when "saves get corrupted", "players lost progress", "add save versioning", "migrate old saves", "is my save system safe", "save file corrupt", "BinaryFormatter", "PlayerPrefs for saves", "add save slots safely", "round-trip test the save", "autosave crash".
index-hint: "Save/load safety: lost or corrupted saves, will old saves break after an update, versions, migrations, backups."
requires: unity-project
---

# save-safety ("Save Our Souls")

Make save/load survive crashes, corruption and game updates, and prove it with tests and a PASS/FAIL table.

Pinned: Unity 6000.3.21f1 (macOS Apple Silicon), Test Framework 1.6.0. No packages (JsonUtility; Newtonsoft only behind `ISaveSerializer`).
Tools are MCP for Unity 10.3 tools; your client may prefix them. `<skills>` = the folder holding these skills; `<skill>` = `<skills>/save-safety`.
Builds on scenario-kit (`Harness.Scenario`: `ScenarioLog`, `ScenarioRng`); install it first.

## When to use / not to use
- Use to audit an existing save system, add versioning/migrations, harden writes, or prove saves survive truncation, bit flips and a crash mid-write.
- architecture-patterns has a basic versioned `JsonSaveStore` for new games; this skill goes deeper (checksum, recovery, typed result, fixtures, fuzz). Both use temp + replace + `.bak`; do not install both for the same slot.
- Not for: gameplay proof (play-verify), recorded input (replay), compile errors (compile-fix-loop), batch runs (headless-ops), balance numbers (balance-pass), measuring time (perf-pass), feel (game-feel-pass). Test scaffolding comes from scenario-kit.

## Inputs
- Unity project root; the game's save code location (or "none yet"); whether a build with saves has been released (ask).
- Current save DTOs and every released version of them (git history, tags, or old save files from testers).

## One-time setup in the game project
1. Copy `<skills>/scenario-kit/templates/Harness.Scenario` to `Assets/Harness/Scenario/` (if absent).
2. Copy `<skill>/templates/Harness.Save` to `Assets/Harness/Save/` (Runtime: `SaveFile`, `SaveMigrations`, `Crc32`, types; Tests: EditMode, PlayMode, Fixtures with a sample DTO).
3. Run compile (headless-ops or MCP `refresh_unity` + `read_console`). Delete `Tests/EditMode/SampleSave.cs` usage when your own DTO and fixtures replace the sample.
4. If the game uses its own asmdefs, add `Harness.Save` to their references.

## Procedure
1. **Audit.** `python3 <skill>/scripts/save_audit.py <project>`; read every finding with its file:line. Also read the save code once by hand: audit is heuristic.
2. **Decide.** Adopt `Harness.Save` (new game, or the save code is small), or harden the existing system to the same guarantees (list below). If a released game has players with saves: ask the user before changing the format (see Rules).
3. **Version + migrations.** Wrap payloads in `SaveFile(name, currentVersion, migrations)`. Treat today's format as v1 (migration-guide.md, "Adopting a game that has no version yet"). Register one step per version bump.
4. **Golden fixtures.** For every released version, snapshot a real, filled-in save into `Tests/Fixtures/vN.save.json` and add a `[TestCase]` to the golden test. Never edit them afterwards.
5. **Replace risky code** found in step 1: direct writes -> `SaveFile.Write`; swallowed load exceptions -> handle `SaveLoadResult.Status` (show a message on Corrupt/TooNew, never start a "new game" over an unreadable file without telling the player); PlayerPrefs blobs -> files; BinaryFormatter -> JSON; `DateTime.Now` -> `UtcNow`.
6. **Run tests**: compile, EditMode, PlayMode (Verify). Expect `[SAVE] fixtures=<n> fuzz=200 failures=0`.
7. **Round-trip evidence (optional).** Save a real game state, load, save again; `python3 <skill>/scripts/save_diff.py a.save b.save --envelope` prints `RESULT: OK identical`.
8. **Report** a table: guarantee | evidence | PASS/FAIL.

Guarantees to report:
| Guarantee | Evidence |
|---|---|
| Round trip is lossless | `roundtrip_equal` |
| Every released version loads and migrates | golden fixtures `fixtures=<n>` |
| Crash mid-write keeps the previous save | `interrupted_previous_intact_*` |
| Corrupt main file recovers from `.bak` or reports Corrupt, never throws | `fuzz` 200 runs |
| Newer-version file is refused and byte-identical afterwards | `future_bytes_identical` |
| A corrupt main never overwrites a good `.bak` | `bak_still_1` |
| No high findings in save_audit | `RESULT: OK` |

## Rules
- Never delete or overwrite a player's save in a migration without a backup. Migrations are pure in-memory transforms; the next `Write` keeps the old file as `.bak`; `SaveFile` also copies the pre-migration file once.
- Ask the user before changing the save format of a released game, and before any one-time importer that touches existing player files.
- Never edit a golden fixture or a shipped migration step. Fix forward with a new version.
- Unknown future version: refuse (`TooNew`), leave the file untouched, do not offer to reset it.
- `Load` and `Write` never throw into the game; the game must act on the typed status.
- Store UTC only; ids/numbers/strings/lists only; no Unity object references. Timestamps are metadata, not game logic.
- Do not weaken a failing test; fix the cause. Do not run player builds to test saves.

## Failure handling / stop conditions
- Fuzz or interrupted-write test fails: the write path is broken (not the test). Stop and report the run index and mode from the `[SAVE] check=fuzz_<i>` line.
- `File.Replace` throws on a platform: see platform-notes.md; do not fall back to direct overwrite.
- A golden fixture fails after your DTO change: the migration is wrong, never the fixture.
- Existing code keeps its own format and cannot adopt the envelope: harden in place with the same guarantees and port the tests; say so in the report.
- More than 2 compile-fix iterations on template code: stop and report the errors with file(line).

## References
- references/migration-guide.md: read when bumping the save version or adopting an unversioned game.
- references/platform-notes.md: read for WebGL, mobile, console or Steam Cloud targets (mostly [UNVERIFIED]).
- `<skills>/architecture-patterns/references/save-system.md`: read when the project uses `JsonSaveStore` and you must keep it.

## Verify
- `python3 <skill>/scripts/save_audit.py <project>` exits 0 (`RESULT: OK`); 1 = a high finding to fix.
- `<skills>/headless-ops/scripts/unity.sh compile` -> `RESULT: OK compile 0 errors`.
- `unity.sh test editmode` and `unity.sh test playmode` -> `RESULT: OK tests ... failed=0` (with MCP: `run_tests`).
- `python3 <skills>/scenario-kit/scripts/scenario_report.py check <log> --expect "SAVE[check=fuzz].result == pass" --expect "last(SAVE.failures) == 0" --expect "count(SAVE[result=fail]) == 0"` -> `RESULT: OK`.
