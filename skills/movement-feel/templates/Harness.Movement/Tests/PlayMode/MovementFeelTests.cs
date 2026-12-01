using System.Collections;
using System.Collections.Generic;
using Harness.Scenario;
using Harness.Scenario.Tests;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Harness.Movement.Tests
{
    /// <summary>
    /// Scenario matrix for the reference motor: each test runs the same scenario at 30, 60 and 144 fps
    /// (Time.captureFramerate) with a 0.02 s physics step, asserts the metrics against the spec, and asserts the
    /// metric spread across frame rates is within spec.fpsSpreadPct.
    /// </summary>
    public class MovementFeelTests : ScenarioFixture
    {
        static readonly int[] Rates = { 30, 60, 144 };
        const float Dt = 0.02f;

        MovementSpec spec;
        GameObject player, ground;
        PlatformerMotor2D motor;
        MovementProbe probe;

        [SetUp] public void MakeSpec() { spec = MovementSpec.CreateDefault(); }
        [TearDown] public void DropSpec() { if (spec != null) Object.DestroyImmediate(spec); }

        void Build(float groundCenterX = 0f, float groundWidth = 80f, float startX = 0f, float startY = 0.505f)
        {
            ground = Spawn("Ground", typeof(BoxCollider2D));
            ground.transform.position = new Vector3(groundCenterX, -0.5f, 0f);   // top surface at y = 0
            ground.GetComponent<BoxCollider2D>().size = new Vector2(groundWidth, 1f);
            player = Spawn("Player", typeof(Rigidbody2D), typeof(BoxCollider2D));
            player.transform.position = new Vector3(startX, startY, 0f);
            Physics2D.SyncTransforms();                                          // body + shapes at their final pose before the first step
            player.GetComponent<Rigidbody2D>().position = new Vector2(startX, startY);
            motor = player.AddComponent<PlatformerMotor2D>();
            motor.spec = spec;
            probe = player.AddComponent<MovementProbe>();
        }

        IEnumerator Teardown()
        {
            probe.Finish();
            Object.Destroy(player); Object.Destroy(ground);
            yield return null;
            yield return new WaitForFixedUpdate();
        }

        static void AssertPct(string what, float actual, float target, float tolPct)
        {
            Assert.IsFalse(float.IsNaN(actual), what + " was not measured");
            Assert.AreEqual(target, actual, target * tolPct / 100f, what + " target " + target + " got " + actual);
        }

        void AssertSpread(string what, List<float> values, float maxPct)
        {
            float min = float.MaxValue, max = float.MinValue, sum = 0;
            foreach (float v in values) { min = Mathf.Min(min, v); max = Mathf.Max(max, v); sum += v; }
            float spread = (max - min) / (sum / values.Count) * 100f;
            ScenarioLog.Emit("MOVE", "scenario", what + "_spread", "spread_pct", spread);
            Assert.LessOrEqual(spread, maxPct, what + " spread across fps " + string.Join("/", values) + " = " + spread + "%");
        }

        // Runs a timeline-driven scenario at every rate; returns the metrics per rate.
        IEnumerator RunTimeline(string name, string script, float seconds, List<MovementMetrics.Result> results)
        {
            foreach (int fps in Rates)
            {
                using (new TimeSettingsScope(fps, Dt))
                {
                    yield return null;
                    Build();
                    yield return Fixed(10);                          // settle onto the ground
                    Assert.IsTrue(motor.Grounded, "should start grounded at " + fps + " fps");
                    probe.Begin(name + "_" + fps + "fps");
                    var driver = player.AddComponent<TimelineInputDriver>();
                    driver.Play(InputTimeline.Parse(script));
                    yield return SimSeconds(seconds);
                    results.Add(probe.Finish());
                    yield return Teardown();
                }
            }
        }

        [UnityTest]
        public IEnumerator HoldJump_ReachesTargetApex_AtAllFrameRates()
        {
            var res = new List<MovementMetrics.Result>();
            yield return RunTimeline("hold_jump", "0.1 press jump; 1.2 release jump", 1.6f, res);
            var apex = new List<float>(); var tApex = new List<float>();
            foreach (var r in res)
            {
                AssertPct("apex_h", r.ApexH, spec.jumpHeight, spec.apexTolerancePct);
                AssertPct("t_apex", r.TApex, spec.timeToApex, spec.tApexTolerancePct);
                apex.Add(r.ApexH); tApex.Add(r.TApex);
            }
            AssertSpread("hold_apex", apex, spec.fpsSpreadPct);
            AssertSpread("hold_t_apex", tApex, spec.fpsSpreadPct);
        }

        [UnityTest]
        public IEnumerator TapJump_IsShorterThanHold_AndStableAcrossFrameRates()
        {
            var res = new List<MovementMetrics.Result>();
            yield return RunTimeline("tap_jump", "0.1 tap jump hold=0.05", 1.2f, res);
            var apex = new List<float>();
            foreach (var r in res)
            {
                Assert.Less(r.ApexH, spec.jumpHeight * 0.5f, "tap jump should be well under full height");
                Assert.Greater(r.ApexH, spec.MinJumpHeight * 0.9f, "tap jump should not be below the release-cut minimum");
                apex.Add(r.ApexH);
            }
            AssertSpread("tap_apex", apex, spec.fpsSpreadPct);
        }

        // ---- coyote --------------------------------------------------------------------------------------------

        IEnumerator CoyoteCase(float afterLeaving, List<int> jumpsOut)
        {
            foreach (int fps in Rates)
            {
                using (new TimeSettingsScope(fps, Dt))
                {
                    yield return null;
                    Build(groundCenterX: -6f, groundWidth: 20f, startX: 0f);     // platform spans x -16..4
                    var input = new ScriptedMoveInput { Horizontal = 1f };
                    motor.Input = input;
                    yield return Fixed(10);
                    probe.Begin("coyote_" + fps + "fps");
                    int guard = 0;
                    while (motor.Grounded && guard++ < 400) yield return new WaitForFixedUpdate();
                    Assert.IsFalse(motor.Grounded, "player never left the ledge at " + fps + " fps");
                    // press so that the step that consumes it happens afterLeaving seconds after the last grounded step
                    guard = 0;
                    while (motor.TimeSinceGrounded + Dt < afterLeaving - 1e-4f && guard++ < 100) yield return new WaitForFixedUpdate();
                    input.Press();
                    yield return Fixed(3);
                    jumpsOut.Add(motor.JumpCount);
                    probe.Finish();
                    yield return Teardown();
                }
            }
        }

        [UnityTest]
        public IEnumerator Coyote_JumpJustInsideWindow_Succeeds()
        {
            var jumps = new List<int>();
            yield return CoyoteCase(spec.coyoteTime - 0.02f, jumps);
            Assert.AreEqual(new List<int> { 1, 1, 1 }, jumps, "jump at coyote-0.02 s must succeed at 30/60/144 fps");
        }

        [UnityTest]
        public IEnumerator Coyote_JumpJustOutsideWindow_Fails()
        {
            var jumps = new List<int>();
            yield return CoyoteCase(spec.coyoteTime + 0.03f, jumps);
            Assert.AreEqual(new List<int> { 0, 0, 0 }, jumps, "jump at coyote+0.03 s must fail at 30/60/144 fps");
        }

        // ---- buffer --------------------------------------------------------------------------------------------

        // Drop from 3 units; press jump when the estimated time to landing first drops to <= timeBeforeLanding.
        IEnumerator BufferCase(float timeBeforeLanding, List<int> jumpsOut)
        {
            foreach (int fps in Rates)
            {
                using (new TimeSettingsScope(fps, Dt))
                {
                    yield return null;
                    Build(startY: 3.5f);
                    var input = new ScriptedMoveInput();
                    motor.Input = input;
                    probe.Begin("buffer_" + fps + "fps");
                    int guard = 0;
                    bool pressed = false;
                    while (!motor.Grounded && guard++ < 300)
                    {
                        yield return new WaitForFixedUpdate();
                        if (!pressed)
                        {
                            float h = player.GetComponent<Rigidbody2D>().position.y - 0.5f;          // feet height above ground top
                            float v = -motor.Velocity.y, g = motor.FallGravity;
                            float tLand = (-v + Mathf.Sqrt(v * v + 2f * g * Mathf.Max(h, 0f))) / g;
                            if (tLand <= timeBeforeLanding) { input.Press(); input.Release(); pressed = true; }
                        }
                    }
                    Assert.IsTrue(pressed, "never pressed before landing at " + fps + " fps");
                    yield return Fixed(6);
                    jumpsOut.Add(motor.JumpCount);
                    probe.Finish();
                    yield return Teardown();
                }
            }
        }

        [UnityTest]
        public IEnumerator Buffer_PressInsideWindowBeforeLanding_Jumps()
        {
            var jumps = new List<int>();
            yield return BufferCase(spec.jumpBuffer - 0.04f, jumps);
            Assert.AreEqual(new List<int> { 1, 1, 1 }, jumps);
        }

        [UnityTest]
        public IEnumerator Buffer_PressOutsideWindowBeforeLanding_DoesNotJump()
        {
            var jumps = new List<int>();
            yield return BufferCase(spec.jumpBuffer + 0.06f, jumps);
            Assert.AreEqual(new List<int> { 0, 0, 0 }, jumps);
        }

        // ---- run ramps -----------------------------------------------------------------------------------------

        [UnityTest]
        public IEnumerator AccelToMaxSpeedAndStop_MatchSpec_AtAllFrameRates()
        {
            var res = new List<MovementMetrics.Result>();
            yield return RunTimeline("run_stop", "0.2 axis move 1; 1.5 axis move 0", 2.4f, res);
            var t95 = new List<float>(); var stop = new List<float>();
            foreach (var r in res)
            {
                AssertPct("accel_t95", r.AccelT95, spec.AccelT95, spec.accelTolerancePct);
                AssertPct("stop_dist", r.StopDist, spec.StopDistance, spec.stopTolerancePct);
                t95.Add(r.AccelT95); stop.Add(r.StopDist);
            }
            AssertSpread("accel_t95", t95, spec.fpsSpreadPct);
            AssertSpread("stop_dist", stop, spec.fpsSpreadPct);
        }

        [UnityTest]
        public IEnumerator FallSpeed_IsClampedToTerminalVelocity()
        {
            spec.terminalVelocity = 12f;
            using (new TimeSettingsScope(60, Dt))
            {
                yield return null;
                Build(startY: 60f);
                motor.Input = new ScriptedMoveInput();
                float minVy = 0f;
                for (int i = 0; i < 150; i++) { yield return new WaitForFixedUpdate(); minVy = Mathf.Min(minVy, motor.Velocity.y); }
                Assert.AreEqual(-12f, minVy, 1e-3f);
                yield return Teardown();
            }
        }
    }
}
