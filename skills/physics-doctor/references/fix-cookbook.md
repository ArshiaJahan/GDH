# Fix cookbook

Entries marked `[UNVERIFIED]` were not run in Unity 6000.3.21f1 during the work that produced this skill. The ones
without the mark were exercised by the tests in templates/Harness.Physics (compile + PlayMode run) unless noted.
Numbers below were measured in Unity 6000.3.21f1 PlayMode on 2026-11-30.

## Rule ids from physics_audit.py
| id | sev | symptom | fix |
|---|---|---|---|
| PHYS001 | high | tunneling, jitter, ignores colliders | stop writing `transform.position/Translate` on a Rigidbody object each frame. Move with velocity in FixedUpdate, or `rb.MovePosition` in FixedUpdate. Direct transform writes are for teleports only (then `Physics.SyncTransforms()` / `Physics2D.SyncTransforms()` if you query right after) |
| PHYS002 | medium | speed or force depends on frame rate, input lag/jitter | read input in Update into a field; apply `linearVelocity` / `AddForce` in FixedUpdate. One-shot impulses (jump) may be applied from Update (Impulse is applied once) but a flag consumed in FixedUpdate is the safer pattern |
| PHYS003 | high | distance per second scales with fps | `velocity` is already metres per second: remove `* Time.deltaTime`. Use deltaTime only for per-frame position steps. Same for `AddForce` (the engine multiplies by the fixed step). Measured, intended speed 4: the wrong mover (velocity set in Update, times deltaTime) gave 0.133 / 0.066 / 0.028 at 30 / 60 / 144 fps; the correct FixedUpdate mover gave 4.0 at all three |
| PHYS004 | medium | kinematic body stutters or skips contacts | call `MovePosition/MoveRotation` from FixedUpdate and enable Interpolate |
| PHYS005 | medium | visible jitter on player or camera target | Rigidbody Interpolation = Interpolate. Measured (144 fps render, 50 Hz physics): jitter 2.39 without interpolation, 0.0007 with Interpolate |
| PHYS006 | medium | fast bodies pass through thin colliders | Collision Detection = Continuous (see below) |
| PHYS007 | low | runs not reproducible | `Random.InitState(seed)` at run start in tests/replays, or a seeded generator (ScenarioRng) |
| PHYS008 | low | none usually | `Time.time` inside FixedUpdate returns the fixed time; write `Time.fixedTime` so a helper called from Update does not change meaning |

## Tunneling
- Rigidbody (3D): `collisionDetectionMode = CollisionDetectionMode.Continuous` (dynamic vs static). `ContinuousDynamic`
  also sweeps against other moving bodies (more expensive). `ContinuousSpeculative` is cheaper and also works for
  kinematic bodies; it can create ghost contacts around corners [UNVERIFIED for ghost contacts, measured only for escapes].
- Rigidbody2D: `collisionDetectionMode = CollisionDetectionMode2D.Continuous`. The 2D enum has only Discrete and Continuous.
- Measured (wall 0.1 m, shot radius 0.05 m, fixed step 0.02 s, 8 shots per cell). Discrete escapes: 0/8 at 5 m/s,
  4/8 at 10, 7/8 (2D) and 6/8 (3D) at 20, 8/8 at 40 and 80. Continuous (2D and 3D) and 3D ContinuousSpeculative: 0/8
  at every speed. The tests assert 0 escapes in Continuous up to 80 m/s and that Discrete leaks at 80 m/s.
- Other levers, in order of preference: thicker collider (at least `speed * fixedDeltaTime`), raycast/`Physics2D.Raycast`
  or `CircleCast` ahead in the projectile script for hitscan-like shots, smaller `fixedDeltaTime` (costs CPU everywhere).
- Continuous detection costs CPU on the bodies that use it only: enable it on projectiles and fast players, not on everything (perf-pass).
- Moving a static collider (wall that moves) is not covered by Continuous; give it a kinematic Rigidbody.

## Jitter
- Interpolate on every Rigidbody the camera follows or the player sees move. `Extrapolate` predicts ahead and can
  overshoot at contacts; prefer Interpolate.
- Camera follow in `LateUpdate` (or Cinemachine with the right Update Method, Smart Update/Late Update) for bodies with
  Interpolate; follow in FixedUpdate only when the body has no interpolation.
- Do not mix: a body moved by physics and also by a script that sets `transform.position`.
- Rendering faster than physics is normal; the fix is interpolation, not a higher `fixedDeltaTime` rate.

## Frame-rate independence
- Input/state sampled in Update, motion applied in FixedUpdate.
- Timers/cooldowns on `Time.time`/`deltaTime` in Update are fine; physics decisions use `Time.fixedDeltaTime` inside FixedUpdate.
- Fixed timestep choice: default 0.02 s (50 Hz). 0.01667 (60 Hz) aligns with 60 fps displays and removes most
  duplicate/missing physics steps on those, at a higher cost for 144 Hz displays with interpolation you do not need it.
  Faster steps (0.005-0.01 s) help tunneling and stacking but multiply physics CPU; measure with perf-pass.
- `Time.maximumDeltaTime` caps catch-up steps after a hitch; leave it unless physics stalls after a long frame.

## Stuck on seams and corners
- 2D: merge tile colliders. Tilemap Collider 2D + Composite Collider 2D (Rigidbody2D Static, Geometry Type Outlines for
  static, Polygons only when the composite is dynamic), set the tile collider `Composite Operation` to Merge; call
  `GenerateGeometry()` when building by script. Single `BoxCollider2D` or `EdgeCollider2D` for flat floors.
- 3D: one long BoxCollider or a merged mesh instead of many adjacent boxes; keep floor tops exactly flush
  (identical y to the last decimal). Capsule-shaped or slightly rounded bottoms on characters slide over small steps better than boxes.
- Use a zero-friction PhysicsMaterial (3D `dynamicFriction/staticFriction = 0`, 2D `friction = 0`) on the character
  and drive motion with velocity so wall contact does not hold the body.
- Measured seam stall: a merged/composite floor was stuck 0 s in 2D and 3D; separate 3D BoxCollider tiles stalled 0.56 s; separate 2D tiles did not snag.
  Whether separate tiles snag depends on size, speed, engine version and settings: the sample test measures both and only asserts on the merged floor.
- `Physics2D.defaultContactOffset` / `Physics.defaultContactOffset` (collision margins): keep the defaults unless a
  specific measured stall requires it; a larger value makes bodies visibly float [UNVERIFIED].

## Physics2D / Physics settings worth knowing
- `Physics2D.simulationMode`, `Physics.simulationMode`: `Script` for tests. Restore afterwards.
- Auto Sync Transforms (`Physics2D.autoSyncTransforms`, `Physics.autoSyncTransforms`) cost CPU; leave off and call SyncTransforms after teleports.
- Velocity/position iterations (2D: `velocityIterations`, `positionIterations`) raise accuracy for stacks and
  jammed corners, not for tunneling [UNVERIFIED].
- `Time.fixedDeltaTime` can be set at runtime; `TimeSettingsScope(fixedDeltaTime:)` restores it.

## API names in Unity 6 (6000.3)
| need | 3D | 2D |
|---|---|---|
| velocity | `Rigidbody.linearVelocity` | `Rigidbody2D.linearVelocity` |
| angular velocity | `Rigidbody.angularVelocity` | `Rigidbody2D.angularVelocity` (float) |
| old name | `Rigidbody.velocity` (obsolete in Unity 6, still compiles with a warning) [UNVERIFIED warning text] | `Rigidbody2D.velocity` (same) |
| drag | `linearDamping`, `angularDamping` | `linearDamping`, `angularDamping` |
| collision mode | `collisionDetectionMode` (`CollisionDetectionMode`) | `collisionDetectionMode` (`CollisionDetectionMode2D`) |
| interpolation | `interpolation` (`RigidbodyInterpolation`) | `interpolation` (`RigidbodyInterpolation2D`) |
| step by script | `Physics.simulationMode = SimulationMode.Script; Physics.Simulate(dt)` | `Physics2D.simulationMode = SimulationMode2D.Script; Physics2D.Simulate(dt)` |
| sync transforms | `Physics.SyncTransforms()` | `Physics2D.SyncTransforms()` |
| composite | n/a | `CompositeCollider2D`, `Collider2D.compositeOperation` (replaces `usedByComposite`) |
YAML fields (for the audit): `m_Interpolate` 0 none / 1 interpolate / 2 extrapolate; `m_CollisionDetection` 0 discrete,
1 continuous, 2 continuous dynamic, 3 continuous speculative (3D); `m_BodyType` (2D) 0 dynamic, 1 kinematic, 2 static.
