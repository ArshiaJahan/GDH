---
name: scenario-kit
description: Shared "Kit and Caboodle" toolkit for deterministic Unity 6 (6000.3) scenario tests. Installs Harness.Scenario (ScenarioLog [TAG] k=v lines, TraceWriter CSV traces, seeded ScenarioRng, StateHash, TimeSettingsScope frame-rate simulation, scripted InputTimeline, ScenarioFixture for PlayMode tests) and scenario_report.py to check and compare the logged values. Use when asked for a "scenario test", a "deterministic PlayMode test", a scripted input timeline, a frame-rate matrix (30/60/144 fps), a state hash for same-seed runs, or "[TAG] log checks"; the movement, puzzle, bug-repro, save and physics skills build on it.
index-hint: "Deterministic scenario tests: scripted input timeline, frame-rate matrix 30/60/144, state hash, [TAG] k=v log checks."
requires: unity-project
---

# scenario-kit  ("Kit and Caboodle")

Write a PlayMode test that runs the same way every time (same seed, same scripted input, simulated frame rate), logs `[TAG] k=v` lines, and check those lines with a script.

Pinned: Unity 6000.3.21f1, Test Framework 1.6.0. Input System is not needed (the kit never references it). `<skills>` = the folder holding these skills.

## When to use / not to use
- Use for a test that must give the same numbers on every run and at several frame rates, or as the base for movement-feel, puzzle-solver, bug-repro, save-safety and physics-doctor.
- Not for acceptance criteria from BACKLOG.md and screenshots (play-verify), recording and replaying a whole run (replay), profiling (perf-pass), juice (game-feel-pass), compile errors (compile-fix-loop), game balance numbers (balance-pass). Run the tests with headless-ops.

## Inputs
- The Unity project root, the behaviour to test, and the numbers that must hold (for example `jump height 2.0 +-5% at 30, 60 and 144 fps`).

## One-time setup in the game project
1. Copy `<skills>/scenario-kit/templates/Harness.Scenario/` to `Assets/Harness/Scenario/` (`Runtime/` and `Tests/`, each with an asmdef; do not copy .meta files). Run compile-fix-loop until 0 errors.
2. Game asmdefs that log or read input add a reference to `Harness.Scenario`. Test asmdefs reference `Harness.Scenario` and `Harness.Scenario.Tests`, `UnityEngine.TestRunner`, `UnityEditor.TestRunner`, with `overrideReferences` true and `nunit.framework.dll`.
3. Prove the kit: `<skills>/headless-ops/scripts/unity.sh test playmode --assembly Harness.Scenario.Tests` must end `RESULT: OK` (ScenarioKitSelfTests).

## Procedure
1. **Log what you will check.** In the game code call `ScenarioLog.Emit("TAG", "key", value, ...)`: one tag per feature (`MOVE`, `PUZZLE`, `REPRO`, `SAVE`, `PHYS`), keys in snake_case, floats are written as `0.######`, bools as 1/0, `Vector3` as `x,y,z`, strings with spaces quoted. Every line goes to the Unity console and to `Logs/harness/scenario/<RunId>/scenario.log`.
2. **Script the input.** `InputTimeline.Parse("0 axis move 1; 0.5 tap jump hold=0.1; 2 release jump")`. Verbs: `press`, `release`, `tap [hold=s]`, `axis <name> <value>`; times are simulated seconds. The game reads it through a small interface (see references/writing-scenarios.md), never from `Input.*`.
3. **Write the test.** Derive from `ScenarioFixture` (fresh scene, seeded `Rng`, `RunId` per test). Call `UseTime(fps)` first, `yield return null` once, then step frames: each frame `timeline.Apply(simTime)`, run the game step, `simTime += Time.deltaTime`. Use `Fixed(n)` for physics steps and `SimSeconds(s)` to wait. Hash the state you care about with `StateHash` and log it.
4. **Matrix.** Add `[Values(30, 60, 144)] int fps` to the test. `Time.captureFramerate` makes `Time.deltaTime` exactly `1/fps`, so each rate is reproducible. Log the result with `fps` as a key.
5. **Run it.** `<skills>/headless-ops/scripts/unity.sh test playmode --filter <TestName> --results Logs/harness/scenario-play.xml` (editor closed) or MCP `run_tests` (editor open). Find the Unity log path in the unity.sh output.
6. **Check the numbers.**
   ```
   python3 <skills>/scenario-kit/scripts/scenario_report.py check <unity.log> \
     --expect 'MOVE[scenario=hold_jump_60fps].apex_h ~ 3.0 +-5%' --expect 'count(MOVE) == 3' --expect 'max(MOVE.penetration) < 0.01'
   python3 <skills>/scenario-kit/scripts/scenario_report.py compare <log30> <log60> <log144> --key MOVE.jump_height --tol 5%
   ```
   `parse <log> --tag MOVE` lists the records. Expression grammar and exit codes are in `scenario_report.py --help`.
7. **Determinism check.** Run the same scenario twice in one test (or two runs) and assert equal `StateHash.Hex`; unequal means hidden state (statics, unseeded random, wall-clock time).

## Rules
- Seed everything: `Rng` from the fixture, never `UnityEngine.Random` or `System.Random`; no `DateTime`, no real-time waits in the scenario.
- Only `Time.deltaTime` and `Time.time` advance the simulation; `UseTime` restores all time settings at teardown, so do not set `Time.captureFramerate` by hand.
- A check with no matching records fails by design ("no records"): a typo in a tag or filter must not pass.
- Never loosen a tolerance to get green; report the real spread and decide with the user.
- Do not commit `Logs/`.

## Failure handling
- Compile error `ScenarioLog does not contain ...`: the asmdef reference to `Harness.Scenario` is missing.
- Hashes differ between two identical runs: bisect what you hash (log each part) and look for statics (domain reload off keeps them), unseeded randomness, `Update` vs `FixedUpdate` order.
- Frame counts differ between fps runs: expected; compare values at a simulated time, not at a frame number.
- `scenario_report.py` exit 3: read the message (bad expression or unreadable log), fix the call, do not change the test.

## References
- references/writing-scenarios.md: read when writing the first test, feeding the timeline into game code, tracing per frame, or when results differ between frame rates.

## Verify
- `unity.sh test playmode --assembly Harness.Scenario.Tests` prints `RESULT: OK` (ScenarioKitSelfTests all passed).
- Your scenario test is `Passed` in the results XML and `scenario_report.py check` ends `RESULT: OK <n> checks` (exit 0) on the Unity log of that run.
- Two runs of the same seed and timeline log the same `hash=`.
