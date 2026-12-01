# REPRO.md template

Save as `Logs/harness/repro/REPRO.md` (or next to the test). Keep it short; link evidence instead of pasting it.

```
# REPRO: <one-line bug title>

## Report
- Symptom:   <what the user sees, in their words + the log line if any>
- Expected:  <what should happen>
- Trigger:   <steps / input / state that precede it>
- Frequency: <always | N of M runs | only on <hardware/fps/platform> | unknown>
- Source:    <report link, Editor.log / Player.log / console.json path, build number, Unity version>

## Reproduction
- Test:      <Assembly>.<Class>.<Method>   (EditMode | PlayMode)
- Command:   unity.sh --project <root> test <playmode|editmode> --filter <TestName> --results <xml>
- Knobs:     REPRO_SEED=<n> REPRO_FPS=<n> REPRO_TIMESCALE=<x> (defaults in ReproEnv)
- Signature: <regex given to check_signature.py --message>   e.g. fired again .* cooldown is
- Verdict:   RIGHT_RED (check_signature.py exit 0) | NOT REPRODUCED after <n> rounds | WRONG_RED (state why)
- Log signature: <id from log_signature.py, count, suspect Assets/...:line> (when a log existed)

## Rounds
| round | factor changed (only one) | value | result (red/green) | note |
|---|---|---|---|---|
| 1 | baseline | seed=12345 fps=60 | green | did not reproduce |
| 2 | frame rate | fps=144 | red | right red, signature matches |

## Shrink
<what was removed while the same signature held; what each remaining line is for>

## Hypothesis
<root cause in 2-4 sentences>. Evidence: <round that flipped red, suspect line, log counts>. Confidence: high|medium|low.
Alternative explanations ruled out: <list with the round/evidence that ruled each out>.

## Fix status
- none (reproduce-only) | proposed: <diff summary> | applied: <commit/diff> + 5/5 passes + full suites no new failures
- Flaky? fail rate before: <red/ran over 20>, after: <red/ran over 20>

## Postmortem suggestion (only when the user wants one)
- What broke: <expected vs actual> - Caught by: nothing|human|gate - Cost: <unknown or measured>
- Root cause: <mechanism, not a person>
- Rule: <prevention rule, e.g. "Never count cooldowns in frames; use Time.deltaTime">
- Enforced by: none (propose: the repro test kept in the suite)
- Applies to: <globs, e.g. Assets/Scripts/Abilities/**>
Hand this to the postmortem skill; it allocates the PM-### id and writes POSTMORTEMS.md.
```
