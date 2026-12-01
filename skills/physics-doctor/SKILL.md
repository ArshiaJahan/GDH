---
name: physics-doctor
description: Reproduces, measures and fixes physics bugs in Unity 6 (6000.3) 2D and 3D games with before/after numbers - tunneling (fast objects passing through thin walls), jitter, getting stuck on tile seams and corners, and behaviour that changes with the frame rate. Static physics_audit.py scan, PlayMode repro tests built on the Scenario Kit (tunnel sweep, frame-rate matrix, seam test, PhysicsProbe jitter metric) and jitter_report.py. Use when bullets go through walls, the player or camera jitters or stutters, a character snags on tile edges or corners, physics feels different at 30/60/144 fps, or someone asks to fix tunneling, set interpolation or continuous collision, or move logic to FixedUpdate.
index-hint: "Physics bugs: tunneling through walls, jitter, stuck on corners, differs at 30 vs 144 fps, FixedUpdate."
requires: unity-project
---

# physics-doctor  ("Phys Ed")

Find the physics cause (tunneling, jitter, snagging, frame-rate dependence), prove it with a number, fix one cause at a time, and show the number again.

Pinned: Unity 6000.3.21f1, Test Framework 1.6.0. Unity 6 API names (`linearVelocity`, `Rigidbody2D.linearVelocity`). `<skills>` = the folder holding these skills.

## When to use / not to use
- Use for: objects passing through colliders, visible stutter on a physics-moved object or the camera that follows it, a body catching on seams between tiles or colliders, a corner it cannot leave, speed/distance that changes with frame rate or vsync.
- Not for: jump height, coyote time, acceleration curves, "feel" (game-feel-pass, movement-feel). Not for the CPU cost of physics (perf-pass). Not for recording and replaying a run (replay). Not for scripted play checks (play-verify), compile errors (compile-fix-loop), batchmode runs (headless-ops), numbers/economy (balance-pass). The shared logging and time tools come from scenario-kit.

## Inputs
- The complaint in one sentence, the scene or prefab involved, 2D or 3D, the worst-case speed and the target frame rate. Ask when missing: a repro with the wrong speed or fps proves nothing.

## One-time setup in the game project
1. scenario-kit installed at `Assets/Harness/Scenario/` (templates/Harness.Scenario).
2. Copy `<skills>/physics-doctor/templates/Harness.Physics/` to `Assets/Harness/Physics/` (Runtime asmdef `Harness.Physics`, Tests asmdef `Harness.Physics.Tests`). Run compile-fix-loop.
3. If the game uses its own asmdefs, add `Harness.Physics` to their references. If the mover or body under test lives in a game asmdef, `Harness.Physics.Tests` must reference that game asmdef (edit `Tests/Harness.Physics.Tests.asmdef`).

## Procedure
1. **Audit.** `python3 <skills>/physics-doctor/scripts/physics_audit.py --project <game> --yaml`. Findings (file:line, rule id, severity, fix hint) are suspects, not proof: the audit is heuristic. Rule list and fixes: references/fix-cookbook.md.
2. **Pick the repro** that matches the complaint (references/measuring.md has the recipes):
   - through walls -> tunnel sweep (`TunnelingSweep2D/3D`): copy it, set the real projectile size, wall thickness, speeds and fixed timestep.
   - jitter -> add `PhysicsProbe` to the moving body, run `InterpolationJitter2D/3D` style test at the target fps.
   - behaves differently per fps -> `FrameRateMatrix2D/3D` with the game's mover instead of the sample movers.
   - stuck on seams/corners -> `SeamAndCorner2D/3D` with the game's collider setup (tiles, tilemap, composite).
3. **Before numbers.** Run the repro (EditMode/PlayMode via headless-ops or MCP `run_tests`). Collect the `[PHYS]` lines: `scenario_report.py parse <log> --tag PHYS` (scenario-kit). Save them as the "before" log. If the repro does not show the bug, fix the repro (speed, fps, geometry) before touching the game.
4. **Fix one cause.** Choose the smallest change from the cookbook. Never combine continuous collision + interpolation + mover rewrite in one step: you cannot tell which one worked.
5. **After numbers.** Same test, same seed. Before/after table: `scenario_report.py parse before.log --tag PHYS` and `scenario_report.py parse after.log --tag PHYS` (one row per record, put them side by side). Pass/fail: `scenario_report.py check after.log --expect "PHYS[kind=tunnel,mode=continuous].escapes == 0"`. Do not use `compare` for before/after: it asserts equality across logs and needs `--tol`. For jitter `jitter_report.py after.csv --baseline before.csv --threshold 0.05`.
6. **Repeat** for the next suspect from the audit. Stop when the complaint's metric meets its threshold.
7. **Report** a before/after table (one row per metric: tunnel escapes per speed, jitter, fps spread, stuck seconds), the changed files, and settings changed (fixed timestep, collision modes). Keep the tests as regression tests.

## Rules
- Measure before changing; every fix is justified by a number that moved.
- Simulate with `TimeSettingsScope` (captureFramerate) or `Physics.simulationMode = Script`; never judge by real-time feel. Restore the settings (the templates do).
- Prefer fixing the cause (move to FixedUpdate, Rigidbody API, Continuous) over raising solver iterations or shrinking the timestep. Changing `Time.fixedDeltaTime` costs CPU: hand the cost check to perf-pass.
- Do not edit ProjectSettings physics values or layers without saying so in the report.
- Do not run Unity player builds. Use PlayMode tests and the editor/batchmode only.
- Anything not run on this Unity version is `[UNVERIFIED]` in the report and in the cookbook.

## Failure handling
- Repro shows no bug: raise speed or lower fps, check the collider really is thin (2D: `size`, 3D: scale), confirm layers collide (Physics matrix).
- Test passes alone but fails with the whole suite: a test left `simulationMode` or `Time` settings changed; the fixture and `TimeSettingsScope` must restore them.
- Numbers noisy: fix the seed (`ScenarioFixture.Seed`), use captureFramerate, run at least 100 physics steps or 2 simulated seconds.
- audit flags too much: add `// physics-audit: ignore PHYS00x` with a reason on the line before, or narrow with `--player-hint/--fast-hint`.
- Hand off: feel complaints -> movement-feel; cost of Continuous/small timestep -> perf-pass.

## References
- references/fix-cookbook.md: read when you have a rule id or a measured cause and need the fix, the 2D vs 3D API names, or the settings trade-offs.
- references/measuring.md: read when building a repro, choosing thresholds, or reading the `[PHYS]` lines and CSV columns.

## Verify
- `python3 <skills>/physics-doctor/scripts/physics_audit.py --project <game> --yaml` exits 0 with `RESULT: OK <n> findings` (or each remaining finding is suppressed with a reason).
- PlayMode tests in `Harness.Physics.Tests` pass (`RESULT: OK` from `unity.sh ... test playmode`), and
  `python3 <skills>/scenario-kit/scripts/scenario_report.py check <log> --expect "PHYS[kind=tunnel,mode=continuous].escapes == 0"` prints `RESULT: OK`.
- `python3 <skills>/physics-doctor/scripts/jitter_report.py <after.csv> --baseline <before.csv>` prints `RESULT: OK` for the jitter complaint.
- The before/after table in the report shows each number moving the right way.
