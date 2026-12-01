# Writing scenarios

All code below is C# 9 and uses only `Harness.Scenario` and NUnit. Put tests in an asmdef that references `Harness.Scenario` and `Harness.Scenario.Tests`.

## 1. Feed the timeline into game code through an interface

The game must not know about the kit. Give it a small input source, and adapt the timeline in the test.

```csharp
// game assembly
public interface IMoveInput { float Horizontal { get; } bool JumpPressed { get; } }

public class Mover : MonoBehaviour {
    public IMoveInput Input;            // set by the real input layer, or by a test
    public float Speed = 5f, JumpSpeed = 8f, Gravity = -20f;
    public float VelocityY; public bool Grounded = true;
    public void Step(float dt) {        // called from Update by the game; tests call it themselves
        var p = transform.position;
        p.x += Input.Horizontal * Speed * dt;
        if (Grounded && Input.JumpPressed) { VelocityY = JumpSpeed; Grounded = false; }
        VelocityY += Gravity * dt; p.y += VelocityY * dt;
        if (p.y <= 0f) { p.y = 0f; VelocityY = 0f; Grounded = true; }
        transform.position = p;
    }
}

// test assembly
sealed class TimelineInput : IMoveInput {
    readonly InputTimeline t; public TimelineInput(InputTimeline t) { this.t = t; }
    public float Horizontal => t.Axis("move");
    public bool JumpPressed => t.ButtonDown("jump");   // true only in the frame the press fired
}
```

If the game reads Update itself, disable that component in the test (`enabled = false`) and call `Step(Time.deltaTime)` yourself, so the order is yours and does not depend on script execution order.

## 2. A frame-rate matrix test

```csharp
public class JumpScenario : ScenarioFixture {
    [UnityTest]
    public IEnumerator JumpApexIsFrameRateIndependent([Values(30, 60, 144)] int fps) {
        UseTime(fps);                                    // Time.captureFramerate = fps
        var go = Spawn("hero"); var m = go.AddComponent<Mover>(); m.enabled = false;
        var tl = InputTimeline.Parse("0.1 tap jump");
        m.Input = new TimelineInput(tl);
        yield return null;                               // first frame after changing time settings
        float t = 0f, apex = 0f; var hash = StateHash.Create();
        while (t < 1.5f) {
            tl.Apply(t);
            m.Step(Time.deltaTime);
            t += Time.deltaTime;
            apex = Mathf.Max(apex, go.transform.position.y);
            hash.Add(go.transform.position);
            yield return null;
        }
        ScenarioLog.Emit("MOVE", "fps", fps, "jump_height", apex, "hash", hash.Hex);
        Assert.Greater(apex, 0f);
    }
}
```

All three rows land in one Unity log: use `check` with `MOVE[fps=30].jump_height ~ 1.55 +-6%` per rate, or `max(...)`/`min(...)` bounds. Semi-implicit Euler gives a small step-size dependence; the tolerance states how much you accept. `compare` is for separate logs (for example two builds or two commits).

## 3. Per-frame trace with TraceWriter

```csharp
using (var trace = new TraceWriter("hero_" + fps, "frame", "t", "x", "y", "vy")) {
    for (int f = 0; f < frames; f++) { /* step */ trace.Row(f, t, pos.x, pos.y, m.VelocityY); yield return null; }
}
```
The CSV is `Logs/harness/scenario/<RunId>/hero_<fps>.csv` (`trace.Path`). Row values use InvariantCulture; the row length must equal the column count. Keep `[TAG]` lines for numbers you assert on and CSV for numbers you plot or diff.

## 4. Pitfalls

- **captureFramerate vs fixedDeltaTime.** `Time.captureFramerate = N` fixes `Time.deltaTime` to `1/N`. It does not change `Time.fixedDeltaTime`: physics still steps at its own rate, so a frame of `1/30` s with `fixedDeltaTime` 0.02 runs 1 or 2 `FixedUpdate`s (1.67 on average). Pass `UseTime(fps, fixedDeltaTime: 0.02f)` to make the value explicit, and test physics rates by varying `fixedDeltaTime`, not fps.
- **Physics runs in FixedUpdate.** After moving a Rigidbody or adding a force, wait with `yield return Fixed(n)` before reading the result; reading `transform.position` in the same frame shows the old value. Set `Physics.simulationMode` or call `Physics.Simulate` only if you own the whole scene.
- **Warm-up frame.** The first frame after `UseTime` may still use the old delta. Yield one frame before you start counting.
- **Statics and domain reload.** With Enter Play Mode Options (domain reload off), statics, static events and singletons survive from the previous test. Reset them in `[SetUp]` or in a `[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]` method, otherwise the second run differs from the first and the hash check fails.
- **Randomness.** `UnityEngine.Random`, `System.Random`, `Guid.NewGuid`, `DateTime.Now` and dictionary iteration order of reference-keyed collections are not reproducible. Inject `Rng` (the fixture's seeded `ScenarioRng`) into the game code.
- **Comparing across frame rates.** Sample at a simulated time (`t >= 1.0f`), not a frame number. Input fires at the first frame whose start time is `>=` the event time, so an event is late by up to one frame (`1/fps`); put that into the tolerance.
- **Hash what matters.** Quantised floats (`1e-4` default) hide noise, but hashing every field of every object makes the test brittle. Hash positions, scores and counters; log the parts separately so a mismatch can be bisected.
- **Headless.** PlayMode batchmode runs through unity.sh with graphics; in the kit's own run the whole matrix took well under a second, so frame rate does not decide the wall-clock cost [UNVERIFIED for heavy scenes].
