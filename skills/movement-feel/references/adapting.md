# Adapting movement-feel to the project's own controller

The procedure measures a controller by adding `MovementProbe` and driving scripted input; the reference `PlatformerMotor2D` is optional. Read the controller first, classify it, then pick the probe setup and the driver for input.

## 1. Detect the pattern

| What you find | Pattern | Probe setup | How scripted input gets in |
|---|---|---|---|
| `Rigidbody2D` + `linearVelocity` set in FixedUpdate | Physics 2D, own velocity | none: auto-detected; `GroundedFunc` if it has its own ground check | replace the input read (see section 3) |
| `Rigidbody2D` + `AddForce` / gravityScale | Physics 2D, force driven | none; expect fps-independent arcs but mass/drag dependent | same |
| `CharacterController.Move` | 3D kinematic capsule | none: uses `velocity` and `isGrounded`; `plane = XY` for a side view, `XZ` for top-down | same |
| `Rigidbody` (3D) | Physics 3D | none: uses `linearVelocity`; grounded by a downward ray | same |
| `transform.position += ...` in Update | custom kinematic, frame driven | `mode = Frame`, `VelocityFunc` (or finite differences), `GroundedFunc` | same; expect fps spread until moved to FixedUpdate |
| Animator root motion or a character package | external | `VelocityFunc` from its state; consider whether feel belongs in its settings | its input hook |

## 2. Add the probe
```csharp
var probe = player.AddComponent<MovementProbe>();
probe.plane = MovementProbe.PlaneMode.XY;                 // XZ for top-down 3D
probe.mode = MovementProbe.SampleMode.FixedStep;          // Frame if the controller moves in Update
probe.GroundedFunc = () => controller.IsGrounded;         // only when auto-detection is wrong
probe.VelocityFunc = () => controller.Velocity;           // optional
probe.Begin("hold_jump_60fps");                           // writes <RunDir>/hold_jump_60fps.csv
// ... run the scenario ...
probe.Finish();                                           // emits [MOVE] scenario=... apex_h=... t_apex=... fps=...
```
Trace columns are `t,x,y,vx,vy,grounded`, one row per physics step (FixedStep) or frame (Frame). For XZ, the z coordinate and z velocity go into the `y`/`vy` columns, so "apex" is meaningless there; use `accel_t95` and `stop_dist`.

## 3. Drive scripted input without rewriting the controller
Smallest change that works, in order of preference:
1. The controller already reads an abstraction (an input component, an interface): implement `IMoveInput` or feed that abstraction from `TimelineMoveInput`.
2. The controller reads `Input.GetKey*` / `InputAction` directly: add one seam, e.g. a static `Func<float> HorizontalOverride` or a bool `UseScriptedInput` plus public fields, used only in tests. Ask before changing gameplay code; this is the one edit beyond the probe.
3. Input System: set a virtual device state (`InputSystem.QueueStateEvent`) from the timeline in FixedUpdate-aligned steps; slower and less deterministic, keep to cases where 1 and 2 are impossible. [UNVERIFIED in this pack]

Drive the timeline on the physics clock (`TimelineInputDriver` ticks per FixedUpdate) so a press lands on a step boundary at every frame rate. Real-keyboard latching in Update is a separate, valid design, but then input timing is quantised to the frame and tap-jump heights legitimately differ between 30 and 144 fps by up to a frame of release time; say so in the report instead of widening tolerances.

## 4. Match numbers to the controller
- Gravity: Rigidbody2D uses `Physics2D.gravity.y * gravityScale`; set `gravityScale = g / 9.81` (or zero it and apply your own).
- Jump: set `linearVelocity.y = v0` at the moment of jumping, not `AddForce` (mass and step dependent).
- Variable jump: on release while `vy > 0`, `vy *= cut` once.
- Fall: when `vy < 0`, gravity times the fall multiplier; clamp to terminal velocity.
- Run: `Mathf.MoveTowards(vx, target, maxSpeed / time * dt)`.
- Integration error: with explicit Euler the apex is about `v0*dt/2` low. Fix by integrating with the average velocity of the step (`pos += (v_old + v_new)/2 * dt`, as PlatformerMotor2D does by handing Box2D the average) or accept and raise v0 slightly; measure either way.
- CharacterController: `Move` takes a displacement, so pass `(v_old + v_new)/2 * dt` and keep your own velocity; `isGrounded` is only valid after a `Move` that pressed down into the floor, so keep a small constant downward component while grounded.

## 5. 3D and top-down notes
- Third-person 3D platformer: same maths on the vertical axis; probe `plane = XY` only if the motion is a side view, otherwise add a `VelocityFunc` returning `(horizontal speed, vertical speed)`.
- Top-down: no jump; the useful metrics are `accel_t95`, `stop_dist` and turn behaviour. Use `plane = XZ` (3D) or XY (2D top-down, gravityScale 0).
- Diagonal speed: check that `|v|` does not exceed `max_speed` when two axes are held (normalise input), as a separate scenario.

## 6. Real input adapter sketch (Input System 1.20) [UNVERIFIED: not compiled in this pack]
```csharp
public class PlayerMoveInput : MonoBehaviour, IMoveInput {
    public InputActionReference move, jump;
    bool latch;
    void OnEnable() { jump.action.performed += _ => latch = true; }
    public float Horizontal => move.action.ReadValue<Vector2>().x;
    public bool JumpHeld => jump.action.IsPressed();
    public bool ConsumeJumpPressed() { bool b = latch; latch = false; return b; }
}
```
