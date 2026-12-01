---
name: bug-repro
description: Turns a vague bug report or a crash/exception log into a minimal automated test that FAILS for the reported reason before any fix, then gates the fix on that test. Triages Editor.log/Player.log/console.json by exception signature, maps frames to Assets/ code, writes an EditMode or deterministic PlayMode test, varies one factor per round (seed, frame rate, timeScale, order, state), rejects "wrong red" failures, shrinks the test, and reports a root-cause hypothesis. Use when "reproduce this bug", "write a failing test first", "it only happens sometimes", "crashes on my machine", "NullReferenceException in the log", "flaky", "fail before you fix", "repro steps".
index-hint: "Reproduce a bug as a failing test before fixing: vague report, 'sometimes', crash or exception log."
requires: unity-project
---

# bug-repro  ("Fail Before You Fix")

Goal: a bug is not understood until a small automated test fails for the reported reason. Build that test first; only then fix, and the fix is accepted only when the same test goes green.

Pinned: Unity 6000.3.21f1, Test Framework 1.6.0, Input System 1.20.x (only when the repro needs input). `<skills>` = the folder holding these skills.

## When to use / not to use
- Use for a bug report, a crash or exception log, "works on my machine", "only on high refresh rate / sometimes / after a while", a regression you want pinned by a test.
- Not for a red console with `error CS...` (compile-fix-loop), judging a feature in Play Mode (play-verify), a recorded input replay (replay), frame-time work (perf-pass), feel tuning (game-feel-pass), numbers (balance-pass). Batchmode mechanics belong to headless-ops; the deterministic scenario helpers belong to scenario-kit.

## Inputs
- The report text and any log: Editor.log, Player.log, a headless-ops log, an MCP `console.json` dump.
- Project root; the suspected feature if the user knows it; whether the user wants a fix (default: no, reproduce and report only).

## One-time setup in the game project
Copy `<skills>/scenario-kit/templates/Harness.Scenario` to `Assets/Harness/Scenario/`, then `<skills>/bug-repro/templates/Harness.Repro` to `Assets/Harness/Repro/` (Runtime: `ReproEnv` + a planted-bug Sample; Tests/PlayMode and Tests/EditMode: the two templates). Run headless-ops `compile`. The two sample tests reproduce a planted bug, so they are skipped unless `REPRO_SAMPLE=1` is set (run them once that way to see a right red); delete `Runtime/Sample` and the two sample tests once you have your own repro. The `Harness.Repro` assembly (including the planted-bug Sample) has `defineConstraints: ["UNITY_INCLUDE_TESTS"]`, so it only exists when test assemblies are compiled and never ships in a player build. Your repro tests live in your own test asmdef that references `Harness.Scenario`, `Harness.Scenario.Tests` (PlayMode) and `Harness.Repro`, plus `UnityEngine.TestRunner` and `UnityEditor.TestRunner`, with `overrideReferences: true`, `precompiledReferences: ["nunit.framework.dll"]` and `defineConstraints: ["UNITY_INCLUDE_TESTS"]` (EditMode ones also `includePlatforms: ["Editor"]`); copy the two template test asmdefs.

## Procedure
1. **Extract the report** into four lines in `REPRO.md` (references/report-template.md): symptom (what is seen), expected, trigger (what the user did), frequency (always / sometimes N of M / only on hardware X). Unknown stays "unknown"; ask at most one question, then continue.
2. **Triage logs.** `python3 <skills>/bug-repro/scripts/log_signature.py <log> [--json]` groups exceptions, LogError calls, compile errors and native-crash markers by signature (kind + type + top 3 frames) with counts, first/last occurrence and the first `Assets/...:line` frame ("suspect"). Pick the group matching the symptom, not the loudest one. Crash classes and what to read: references/triage.md.
3. **Locate the suspect code.** Open the suspect frame and its callers; read the fields and time/frame/ordering assumptions it makes (frame counts, `Time.deltaTime` clamps, Update vs FixedUpdate, event order, statics, `Random`). Write one sentence: "I expect X to fail when Y".
4. **Write the test** (the template is the pattern; copy it, do not edit the sample):
   - Pure logic, no scene or time: EditMode test (`Tests/EditMode/ReproEditModeTest.cs`).
   - Anything with MonoBehaviours, time, physics or input: PlayMode `ScenarioFixture` test (`Tests/PlayMode/ReproPlayModeTest.cs`) with a fixed seed (`REPRO_SEED`), `UseTime(fps, fixedDeltaTime, timeScale)` and, for input, `InputTimeline`.
   - The assertion message IS the signature: write it as the symptom in words ("ability fired again 0.50s after firing, cooldown is 1.00s"). Setup assertions get a different prefix (`setup: ...`) so they can never be confused with the bug.
   - Knobs come from environment variables with defaults (`ReproEnv`: `REPRO_SEED`, `REPRO_FPS`, `REPRO_TIMESCALE`, `REPRO_ROUND`); emit `ScenarioLog.Emit("REPRO", "round", n, "seed", s, "fps", f, "result", "red|green")` before asserting.
5. **Run it** through headless-ops (editor closed): `<skills>/headless-ops/scripts/unity.sh --project <root> test playmode|editmode --filter <TestName> --results Logs/harness/repro/r1.xml`. With an editor open use MCP `run_tests` (see headless-ops).
6. **Did it fail?** Run `check_signature.py <xml> --test <TestName> --message '<regex of the symptom>'` (exit 0 right red, 1 passed, 2 wrong red, 3 usage). On exit 1 (not reproduced) run rounds, **changing exactly ONE factor per round**, in this order unless the report says otherwise: seed, frame rate (30/60/144), timeScale, order of operations, starting state. Up to 8 rounds. Use `scripts/repro_matrix.sh --project <root> --filter <TestName> --vary REPRO_FPS=30,60,144` to run a factor sweep in one go (it defaults to PlayMode; add `--platform editmode` for EditMode tests). Log each round in `REPRO.md` (round, factor changed, value, result). After 8 rounds without red: stop, report what was ruled out and ask for more data (a log, a save, a build number). Do not weaken the assertion to get a red.
7. **Right red only.** A red whose message does not match the reported symptom (NullReferenceException in your test code, a missing component, a scene that did not load, a setup assertion) is a wrong red: exit 2. Fix the test, never "accept" it.
8. **Shrink.** Remove one setup step, one frame, one object, one random draw at a time and rerun; keep a removal only if `check_signature.py` still exits 0. Stop when every remaining line is needed. Keep the fixed seed in the file.
9. **Report** with references/report-template.md: root-cause hypothesis with evidence (the log signature, the round that flipped red, the suspect line), the failing test name and signature regex, rounds tried, fix status. When the user wants a postmortem, add a suggested entry for the postmortem skill (the report template has the block); do not write POSTMORTEMS.md yourself.
10. **Fix only if asked**, through compile-fix-loop discipline: smallest change at the suspect, then (a) the repro test passes 5 runs in a row (`repro_matrix.sh --repeat 5`, then `check_signature.py --expect-pass 5 <xmls> --test <TestName>`), (b) the full EditMode and PlayMode suites show no new failures versus the run before the fix. If the bug is flaky, record the fail rate over 20 runs before and after (`--repeat 20`, the table prints `FAIL RATE: red/ran`).

## Rules
- No fix before a right-red test exists, unless the user explicitly says to skip the repro.
- One factor per round; log every round, including the green ones.
- The test must not depend on wall-clock time, real rendering, network or machine speed; use `TimeSettingsScope` frame rates and a seeded `ScenarioRng`.
- Never add `[Ignore]`, `[Explicit]` or a retry attribute to a repro test to make a suite pass; a known-red repro lives in the `Repro` category and is reported, not hidden.
- Never edit `Library/`, never mutate the user's real saves; repro state is built in the test.

## Failure handling
- `unity.sh` exit 3/4/124: see headless-ops (setup, project open in an editor, timeout). Exit 2 with a right red is the success case here.
- `no tests ran`: the filter or asmdef references are wrong (the repro asmdef needs `UNITY_INCLUDE_TESTS` and nunit references).
- Log has no `Assets/` frames (stripped IL2CPP build, native crash): triage.md; reproduce from the symptom instead and say the stack could not be mapped.
- Green after 8 rounds, or red only on a device you cannot run: report it as not reproduced, with the rounds table.

## References
- references/report-template.md: read when writing REPRO.md or the final report (includes the postmortem suggestion block).
- references/triage.md: read when the log shows a crash, hang, out-of-memory, a native stack, or IL2CPP frames.

## Verify
- `python3 <skills>/bug-repro/scripts/log_signature.py <log>` ends with `RESULT: OK <n> signatures`.
- Red proof: `python3 <skills>/bug-repro/scripts/check_signature.py <results.xml> --test <TestName> --message '<regex>'` exits 0 and prints `RESULT: RIGHT_RED`.
- Green proof after a fix: `check_signature.py --expect-pass 5 <5 xmls> --test <TestName>` exits 0 (`RESULT: OK 5 consecutive passes`) and `unity.sh test editmode` / `test playmode` end with `RESULT: OK` for the full suites.
- `REPRO.md` exists with symptom, test name, signature, rounds, hypothesis and fix status.
