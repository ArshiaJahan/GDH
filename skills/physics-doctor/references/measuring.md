# Measuring physics problems

How to build a repro, which numbers to take, and how to read them. Everything logs through the Scenario Kit
(`ScenarioLog.Emit("PHYS", ...)`) so `scenario_report.py` can check and compare it.

## Two ways to run physics deterministically
- **Script mode** (tunnel sweep, seam test): `Physics.simulationMode = SimulationMode.Script` /
  `Physics2D.simulationMode = SimulationMode2D.Script`, then call `Physics.Simulate(dt)` / `Physics2D.Simulate(dt)`
  yourself. No frames needed, fast, exact. Always restore the previous mode in `finally`.
- **Real loop with a simulated frame rate** (frame-rate matrix, jitter): `new TimeSettingsScope(fps, fixedDeltaTime)`
  sets `Time.captureFramerate`, so `Time.deltaTime` is exactly `1/fps`, and `[UnityTest]` yields frames. Use this
  whenever Update/FixedUpdate ordering or interpolation is part of the bug.

## `[PHYS]` lines
| line | keys | meaning |
|---|---|---|
| `kind=tunnel` | `dim`, `speed`, `mode`, `escapes`, `shots` | projectiles that ended up behind the wall out of `shots`; `mode` = discrete, continuous, speculative (3D) |
| `kind=framerate` | `dim`, `mover`, `fps`, `eff_speed`, `intended` | measured units per second of a mover at that frame rate |
| `kind=framerate_spread` | `dim`, `mover`, `spread` | (max-min)/mean of `eff_speed` over 30/60/144 fps; correct movers are below 0.01 |
| `kind=jitter` | `name`, `axis`, `frames`, `speed`, `jitter` | written by `PhysicsProbe.Finish()` |
| `kind=jitter_case` | `dim`, `interp`, `jitter`, `speed` | interpolation off/on comparison |
| `kind=seam` | `dim`, `floor` (tiles/merged), `stuck`, `progress`, `expected`, `escape` | seconds stalled on the floor before the corner; distance covered vs expected; seconds to leave the corner |

Checks: `scenario_report.py check run.log --expect "PHYS[kind=tunnel,mode=continuous].escapes == 0"`,
`--expect "max(PHYS[kind=seam,floor=merged].stuck) <= 0.1"`.
Before/after: `scenario_report.py parse before.log --tag PHYS` and `scenario_report.py parse after.log --tag PHYS`, then `check after.log --expect ...` for the pass condition.
`compare` only asserts that a value is equal across logs (`--tol` is required): to assert a record did not change, use `scenario_report.py compare before.log after.log --key PHYS.escapes --where kind=tunnel,dim=3,speed=80,mode=discrete --tol 0` with a `--where` that matches exactly one record per log. It fails when the value moved, so it is not a before/after improvement check.

## Jitter metric
`PhysicsProbe` (Runtime) samples in `LateUpdate`: the rendered position (`transform.position` of the visual) and
`Rigidbody.position`. CSV `physics_<name>.csv` in the run folder: `t, render_x/y/z, physics_x/y/z`.
jitter = rms(v[i+1] - v[i]) / mean(|v|) with v[i] the rendered velocity between frames; that is the RMS of the second
difference of the rendered position normalised by speed. 0 = smooth, about 1 = stall-and-jump.
`jitter_report.py` computes the same from the CSV (`--axis`, `--skip-seconds`, `--threshold 0.05`, `--baseline`).
Typical cause table: rendering faster than the fixed step without Interpolate (jitter above 0.3 at 144 fps / 50 Hz);
camera following in Update while the body moves in FixedUpdate; moving transforms directly.
The camera has to be measured too: put the probe on the camera's transform (Visual) when the body is smooth but the
screen is not.

## Recipes
- **Tunneling:** thickness of the wall in metres, projectile radius, speeds from the game design, `Time.fixedDeltaTime`.
  A step of `speed * fixedDeltaTime` larger than `wall thickness + 2 * radius` can skip the wall in Discrete mode.
  The sample uses 0.1 m wall, 0.05 m radius, 0.02 s step, so Discrete starts to leak between 10 and 20 m/s.
  Several shots with random sub-step start phase are needed: a single shot can pass or hit by luck.
- **Frame-rate dependence:** replace `WrongMover`/`CorrectMover` with the game's component; keep `FixedSampler`
  (it measures distance over `Time.fixedTime`, which removes end-of-run quantisation). Compare at least 30, 60, 144.
  Also run once with `Time.timeScale` 0.5 if the game uses slow motion.
- **Seam/corner:** reproduce the game's floor (many tile colliders, Tilemap Collider 2D with and without Composite
  Collider 2D, or a mesh). Push with the same mechanism as the game (velocity in FixedUpdate, AddForce, MovePosition).
  `stuck` counts steps where the horizontal speed fell under half the push.

## Reading results honestly
- Engine behaviour differs by version and settings: if the "tiles" floor does not snag in your run, say so; the
  merged floor is still the recommended setup, and the measurement shows no regression.
- A test that passes at the sample's numbers says nothing about the game's numbers: edit the thresholds and geometry.
