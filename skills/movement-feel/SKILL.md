---
name: movement-feel
description: Tunes a character controller (2D platformer first; 3D and top-down notes included) from target numbers and proves it with measured arcs. Derives gravity, jump speed, variable-jump cut, fall gravity, accel/decel, coyote time and jump buffer from jump height and time-to-apex, adds a MovementProbe to the user's own controller (or ships a reference PlatformerMotor2D), runs a scripted scenario matrix at 30/60/144 fps through Harness.Scenario, and reports apex height, apex time, hang time, accel_t95 and stop distance with PASS/FAIL. Use when jumping feels floaty, heavy or inconsistent between machines, when someone gives target jump height or apex time, asks for coyote time, jump buffering, variable jump height, or says the jump differs at 30 vs 144 fps.
index-hint: "Controller feel from numbers: jump height, coyote time, jump buffer, accel; floaty jump; measured arcs."
requires: unity-project
---

# movement-feel  ("Jump Street")

Turn "the jump feels floaty" into numbers: derive the physics from targets, measure the real arcs with a probe, and iterate until the table passes at every frame rate.

Pinned: Unity 6000.3.21f1, Test Framework 1.6.0, Input System 1.20.x (only if you wire real input), Rigidbody2D `linearVelocity` (Unity 6 name). `<skills>` = the folder holding these skills.
Builds on scenario-kit (Harness.Scenario: ScenarioLog, TraceWriter, InputTimeline, TimeSettingsScope, ScenarioFixture); install that first.

## When to use / not to use
- Use for jump arcs, gravity, variable jump, coyote time, jump buffering, run accel/decel/stop distance, terminal speed, "feels different on my laptop", or porting a feel from another game by its numbers.
- Not for juice such as shake, squash, hit stop, particles (game-feel-pass), frame time or GC (perf-pass), whether a mechanic works at all (play-verify, replay), balance numbers (balance-pass), compile errors (compile-fix-loop), batchmode plumbing (headless-ops). Scenario plumbing itself is scenario-kit.

## Inputs
- Targets: jump height H (world units), time to apex T (s), tap-jump minimum height, fall speed feel, max speed, accel and stop times, coyote and buffer windows. From the user or the GDD. If missing, propose a start from references/feel-numbers.md (rules of thumb) and say so; do not invent "correct" values.
- The controller to tune: the reference motor, or the project's own (read it first).

## One-time setup in the game project
1. scenario-kit installed at `Assets/Harness/Scenario/` (Runtime + Tests).
2. Copy `<skills>/movement-feel/templates/Harness.Movement/` to `Assets/Harness/Movement/` (Runtime, Tests/EditMode, Tests/PlayMode). Run compile-fix-loop. Delete `Tests/` if the project must not carry tests. If the game uses its own asmdefs, add `Harness.Movement` to their references. If the controller lives in a game asmdef, the test asmdef `Harness.Movement.Tests.PlayMode` must reference that game asmdef.
3. Only for your own controller: add `MovementProbe` to the player object (see references/adapting.md). The reference motor is optional.

## Procedure (cap: 5 tune rounds, then report what blocks)
1. **Read the controller.** Find where velocity is set (Update vs FixedUpdate), the motion type (Rigidbody2D, Rigidbody, CharacterController, kinematic custom, Transform), gravity source (Physics2D gravity, gravityScale, own code), jump code, ground check. Detect the pattern with references/adapting.md; write it in one line.
2. **Get targets.** Fill the table: H, T, tap height, max speed, accel_time, decel_time, coyote, buffer, tolerances.
3. **Derive.** `python3 <skills>/movement-feel/scripts/derive.py forward --height H --apex-time T --min-height h --fall-mult m --terminal v --spec-json spec_jump.json` prints g = 2H/T^2, v0 = 2H/T, the release cut and fall gravity, and writes the jump spec for step 7. For the run scenario run it again with `--max-speed s --accel-time a --decel-time d --spec-json spec_run_full.json` (adds accel_t95 and stop_dist targets). Each ScenarioFixture test writes its own run folder and `analyze_arcs.py` fails a spec'd metric no passed trace measured, so keep one spec per scenario: remove `apex_h` and `t_apex` from the run spec (`python3 -c "import json;s=json.load(open('spec_run_full.json'));[s.pop(k) for k in ('apex_h','t_apex')];json.dump(s,open('spec_run.json','w'))"`). Put the numbers in a `MovementSpec` asset (reference motor) or into the controller's fields.
4. **Probe.** Reference motor: it is already probed by the tests. Own controller: add `MovementProbe`, pick `plane` (XY side view, XZ top-down) and `mode` (FixedStep if physics moves it, Frame if it moves in Update), and give it `VelocityFunc`/`GroundedFunc` if auto-detection fails.
5. **Baseline.** Measure the controller as it is before changing anything: `derive.py fit --apex-h <measured> --t-apex <measured> ...` shows its effective g and v0, which tells you what to change.
6. **Run the scenario matrix** at 30, 60 and 144 fps (TimeSettingsScope with a fixed physics step): hold jump, tap jump, coyote just inside and just outside, buffer just inside and just outside, accelerate then stop. See Verify for the commands (headless-ops) and `Tests/PlayMode/MovementFeelTests.cs` as the pattern to copy for your own controller.
7. **Analyze, one scenario at a time**, passing only that scenario's traces (the three frame rates) and its spec: `python3 <skills>/movement-feel/scripts/analyze_arcs.py Logs/harness/scenario/<run>/hold_jump_*fps.csv --spec spec_jump.json` (hold jump only; the tap apex is lower by design, so never pass tap traces with the jump spec), and `analyze_arcs.py Logs/harness/scenario/<run>/run_stop_*fps.csv --spec spec_run.json`. `<run>` is the folder of the test that wrote those CSVs. Each prints the metrics table, PASS/FAIL and the spread across the frame rates. Check the tap apex separately with `scenario_report.py check scenario.log --expect "MOVE[scenario=tap_jump_60fps].apex_h ~ <h> +-5%"`.
8. **Adjust and repeat.** Change one thing per round: wrong apex_h -> gravity/jump speed from derive.py; apex fine but tap too tall -> release cut; fps spread -> fix the motor (below), never widen the tolerance; accel/stop off -> ramp times. Re-run 6 and 7.
9. **Report** the final table (target, measured at 30/60/144, spread, PASS/FAIL) and the numbers now in the spec. Hand off: feel flat -> game-feel-pass; frame time -> perf-pass.

## Rules
- Simulate in FixedUpdate with a constant step; read input in Update (latched) or per step; interpolate rendering. Anything in Update that moves the body is the usual cause of fps-dependent jumps.
- Never loosen a test tolerance or the 2% spread to get green; fix the controller. State tolerances from the targets, not from the measurement.
- Targets are the user's; ranges in references/feel-numbers.md are rules of thumb, not measured facts.
- Do not edit the user's controller to add test hooks beyond the probe unless asked; the probe reads state, it never changes it.
- Metrics are measured on a flat floor with scripted input on simulated time; slopes, moving platforms and moving cameras need their own scenarios.
- Keep traces and logs under `Logs/harness/scenario/` (not committed).

## Failure handling
- Probe CSV has no jump (apex_h `-`): the trace never showed grounded -> airborne with vy > 0.5. Check `GroundedFunc`, ground layer, and that the input reached the controller (timeline names `jump`/`move`).
- apex_h is 5-10% low for a controller you wrote: explicit Euler integration (`pos += v*dt` after `v += g*dt`) loses about v0*dt/2; use average velocity or lower dt (see references/adapting.md).
- Arcs differ between fps: movement or input handled in Update, `Time.deltaTime` in physics math, or interpolation missing. Move to FixedUpdate.
- Coyote test fails inside the window: ground check requires the whole collider to clear, or `grounded` flips late; log `TimeSinceGrounded`.
- Unity project open in an editor: use MCP `run_tests` instead of batchmode (headless-ops explains the choice).

## References
- references/feel-numbers.md: read when proposing start values, choosing tolerances, or when targets are vague.
- references/adapting.md: read when the controller is not the reference motor (CharacterController, Rigidbody, kinematic, 3D, top-down, Input System), and for the integration-error maths.
- scripts/derive.py and scripts/analyze_arcs.py: `--help` has the formulas and the CSV/spec formats.

## Verify
1. Unity: `<skills>/headless-ops/scripts/unity.sh compile` ends `RESULT: OK`; `unity.sh test editmode` and `unity.sh test playmode --assembly Harness.Movement.Tests.PlayMode` end `RESULT: OK tests ... failed=0`.
2. `python3 <skills>/scenario-kit/scripts/scenario_report.py check Logs/harness/scenario/<run>/scenario.log --expect "MOVE[scenario=hold_jump_60fps].apex_h ~ 3.0 +-5%"` ends `RESULT: OK 1 checks` (use the target values from your spec).
3. Each `analyze_arcs.py ... --spec <spec>` run from step 7 exits 0 and its last line is `RESULT: OK <n> checks`.
