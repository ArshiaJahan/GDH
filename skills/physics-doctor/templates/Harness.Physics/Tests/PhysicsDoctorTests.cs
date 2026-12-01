using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using Harness.Scenario;
using Harness.Scenario.Tests;

namespace Harness.PhysDoctor.Tests
{
    /// <summary>Movers used by the frame-rate and jitter tests. WrongMover is deliberately wrong.</summary>
    public abstract class TestMover : MonoBehaviour
    {
        public float Speed = 4f;
        protected Rigidbody Rb3;
        protected Rigidbody2D Rb2;
        void Awake() { Rb3 = GetComponent<Rigidbody>(); Rb2 = GetComponent<Rigidbody2D>(); }
        protected void SetVelocityX(float vx)
        {
            if (Rb3 != null) Rb3.linearVelocity = new Vector3(vx, 0f, 0f);
            else Rb2.linearVelocity = new Vector2(vx, 0f);
        }
    }

    /// <summary>Velocity written in Update and scaled by deltaTime: distance per second depends on the frame rate.</summary>
    public sealed class WrongMover : TestMover { void Update() { SetVelocityX(Speed * Time.deltaTime); } }

    /// <summary>Velocity written in FixedUpdate, in units per second.</summary>
    public sealed class CorrectMover : TestMover { void FixedUpdate() { SetVelocityX(Speed); } }

    /// <summary>Remembers the first and last (x, fixedTime) seen in FixedUpdate.</summary>
    public sealed class FixedSampler : MonoBehaviour
    {
        public Func<float> ReadX;
        public float X0, T0, X1, T1;
        bool first = true;
        void FixedUpdate()
        {
            float x = ReadX(), t = Time.fixedTime;
            if (first) { X0 = x; T0 = t; first = false; }
            X1 = x; T1 = t;
        }
        public float EffectiveSpeed { get { return (X1 - X0) / Mathf.Max(1e-6f, T1 - T0); } }
    }

    public class PhysicsDoctorTests : ScenarioFixture
    {
        // ---- tunable thresholds (edit for your game) ----
        public static float[] Speeds = { 5f, 10f, 20f, 40f, 80f };   // m/s
        public static float ContinuousMaxSpeed = 80f;                 // continuous mode must have 0 escapes up to this
        public static float WallThickness = 0.1f;                     // m
        const float StepDt = 0.02f;                                   // fixed timestep used by the sweeps
        const int Shots = 8;                                          // projectiles per (dim, mode, speed)

        // =============================================================== (1) tunneling sweep

        [Test]
        public void TunnelingSweep3D()
        {
            var modes = new[]
            {
                new KeyValuePair3D("discrete", CollisionDetectionMode.Discrete),
                new KeyValuePair3D("continuous", CollisionDetectionMode.Continuous),
                new KeyValuePair3D("speculative", CollisionDetectionMode.ContinuousSpeculative),
            };
            var prev = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            try
            {
                int discreteAtMax = -1;
                foreach (float speed in Speeds)
                    foreach (var m in modes)
                    {
                        int esc = Tunnel3D(speed, m.Mode);
                        ScenarioLog.Emit("PHYS", "kind", "tunnel", "dim", "3d", "speed", speed, "mode", m.Name,
                            "escapes", esc, "shots", Shots);
                        if (m.Name == "continuous" && speed <= ContinuousMaxSpeed)
                            Assert.AreEqual(0, esc, "3D continuous mode let a projectile through at " + speed + " m/s");
                        if (m.Name == "discrete" && Mathf.Approximately(speed, Speeds[Speeds.Length - 1])) discreteAtMax = esc;
                    }
                Assert.Greater(discreteAtMax, 0, "detector check: discrete mode should tunnel at the top speed");
            }
            finally { Physics.simulationMode = prev; }
        }

        [Test]
        public void TunnelingSweep2D()
        {
            var modes = new[]
            {
                new KeyValuePair2D("discrete", CollisionDetectionMode2D.Discrete),
                new KeyValuePair2D("continuous", CollisionDetectionMode2D.Continuous),
            };
            var prev = Physics2D.simulationMode;
            Physics2D.simulationMode = SimulationMode2D.Script;
            try
            {
                int discreteAtMax = -1;
                foreach (float speed in Speeds)
                    foreach (var m in modes)
                    {
                        int esc = Tunnel2D(speed, m.Mode);
                        ScenarioLog.Emit("PHYS", "kind", "tunnel", "dim", "2d", "speed", speed, "mode", m.Name,
                            "escapes", esc, "shots", Shots);
                        if (m.Name == "continuous" && speed <= ContinuousMaxSpeed)
                            Assert.AreEqual(0, esc, "2D continuous mode let a projectile through at " + speed + " m/s");
                        if (m.Name == "discrete" && Mathf.Approximately(speed, Speeds[Speeds.Length - 1])) discreteAtMax = esc;
                    }
                Assert.Greater(discreteAtMax, 0, "detector check: discrete mode should tunnel at the top speed");
            }
            finally { Physics2D.simulationMode = prev; }
        }

        struct KeyValuePair3D { public string Name; public CollisionDetectionMode Mode; public KeyValuePair3D(string n, CollisionDetectionMode m) { Name = n; Mode = m; } }
        struct KeyValuePair2D { public string Name; public CollisionDetectionMode2D Mode; public KeyValuePair2D(string n, CollisionDetectionMode2D m) { Name = n; Mode = m; } }

        int Tunnel3D(float speed, CollisionDetectionMode mode)
        {
            var root = Spawn("tunnel3d");
            var wall = Spawn("wall", typeof(BoxCollider));
            wall.transform.SetParent(root.transform, false);
            wall.GetComponent<BoxCollider>().size = new Vector3(WallThickness, 40f, 40f);
            var bodies = new Rigidbody[Shots];
            for (int i = 0; i < Shots; i++)
            {
                var go = Spawn("shot" + i, typeof(SphereCollider), typeof(Rigidbody));
                go.transform.SetParent(root.transform, false);
                go.GetComponent<SphereCollider>().radius = 0.05f;
                go.transform.position = new Vector3(-(2f + Rng.Range(0f, 0.4f)), -3.5f + i, 0f);
                var rb = go.GetComponent<Rigidbody>();
                rb.useGravity = false;
                rb.collisionDetectionMode = mode;
                rb.linearVelocity = new Vector3(speed, 0f, 0f);
                bodies[i] = rb;
            }
            Physics.SyncTransforms();
            int steps = Mathf.Max(20, Mathf.CeilToInt((3f / speed + 0.3f) / StepDt));
            for (int s = 0; s < steps; s++) Physics.Simulate(StepDt);
            int escapes = 0;
            foreach (var rb in bodies) if (rb.position.x > 0.3f) escapes++;
            DestroyImmediate(root);
            return escapes;
        }

        int Tunnel2D(float speed, CollisionDetectionMode2D mode)
        {
            var root = Spawn("tunnel2d");
            var wall = Spawn("wall", typeof(BoxCollider2D));
            wall.transform.SetParent(root.transform, false);
            wall.GetComponent<BoxCollider2D>().size = new Vector2(WallThickness, 40f);
            var bodies = new Rigidbody2D[Shots];
            for (int i = 0; i < Shots; i++)
            {
                var go = Spawn("shot" + i, typeof(CircleCollider2D), typeof(Rigidbody2D));
                go.transform.SetParent(root.transform, false);
                go.GetComponent<CircleCollider2D>().radius = 0.05f;
                go.transform.position = new Vector3(-(2f + Rng.Range(0f, 0.4f)), -3.5f + i, 0f);
                var rb = go.GetComponent<Rigidbody2D>();
                rb.gravityScale = 0f;
                rb.collisionDetectionMode = mode;
                rb.linearVelocity = new Vector2(speed, 0f);
                bodies[i] = rb;
            }
            Physics2D.SyncTransforms();
            int steps = Mathf.Max(20, Mathf.CeilToInt((3f / speed + 0.3f) / StepDt));
            for (int s = 0; s < steps; s++) Physics2D.Simulate(StepDt);
            int escapes = 0;
            foreach (var rb in bodies) if (rb.position.x > 0.3f) escapes++;
            DestroyImmediate(root);
            return escapes;
        }

        static void DestroyImmediate(GameObject go) { UnityEngine.Object.DestroyImmediate(go); }

        // =============================================================== (2) frame-rate matrix

        [UnityTest] public IEnumerator FrameRateMatrix3D() { return FrameRateMatrix(false); }
        [UnityTest] public IEnumerator FrameRateMatrix2D() { return FrameRateMatrix(true); }

        IEnumerator FrameRateMatrix(bool is2D)
        {
            string dim = is2D ? "2d" : "3d";
            int[] rates = { 30, 60, 144 };
            float speed = 4f;
            var wrong = new float[rates.Length];
            var right = new float[rates.Length];
            for (int m = 0; m < 2; m++)
                for (int r = 0; r < rates.Length; r++)
                {
                    using (new TimeSettingsScope(rates[r], 0.02f))
                    {
                        var go = Spawn("mover");
                        var sampler = go.AddComponent<FixedSampler>();
                        if (is2D)
                        {
                            var rb = go.AddComponent<Rigidbody2D>(); rb.gravityScale = 0f;
                            sampler.ReadX = () => rb.position.x;
                        }
                        else
                        {
                            var rb = go.AddComponent<Rigidbody>(); rb.useGravity = false;
                            sampler.ReadX = () => rb.position.x;
                        }
                        TestMover mover = m == 0 ? (TestMover)go.AddComponent<WrongMover>() : go.AddComponent<CorrectMover>();
                        mover.Speed = speed;
                        yield return SimSeconds(6f);
                        float eff = sampler.EffectiveSpeed;
                        if (m == 0) wrong[r] = eff; else right[r] = eff;
                        ScenarioLog.Emit("PHYS", "kind", "framerate", "dim", dim, "mover", m == 0 ? "wrong" : "correct",
                            "fps", rates[r], "eff_speed", eff, "intended", speed);
                        UnityEngine.Object.Destroy(go);
                        yield return null;
                    }
                }
            float wrongSpread = Spread(wrong), rightSpread = Spread(right);
            ScenarioLog.Emit("PHYS", "kind", "framerate_spread", "dim", dim, "mover", "wrong", "spread", wrongSpread);
            ScenarioLog.Emit("PHYS", "kind", "framerate_spread", "dim", dim, "mover", "correct", "spread", rightSpread);
            Assert.Less(rightSpread, 0.01f, "correct (FixedUpdate) mover must not depend on frame rate");
            Assert.Greater(wrongSpread, 0.1f, "detector check: the wrong (Update * deltaTime) mover must show a clear spread");
            Assert.Greater(wrongSpread, rightSpread * 10f);
        }

        /// <summary>(max - min) / mean.</summary>
        static float Spread(float[] v)
        {
            float lo = v[0], hi = v[0], sum = 0f;
            foreach (float f in v) { lo = Mathf.Min(lo, f); hi = Mathf.Max(hi, f); sum += f; }
            float mean = sum / v.Length;
            return Mathf.Abs(mean) < 1e-9f ? float.NaN : (hi - lo) / Mathf.Abs(mean);
        }

        // =============================================================== (2b) interpolation / jitter

        [UnityTest] public IEnumerator InterpolationJitter3D() { return InterpolationJitter(false); }
        [UnityTest] public IEnumerator InterpolationJitter2D() { return InterpolationJitter(true); }

        IEnumerator InterpolationJitter(bool is2D)
        {
            string dim = is2D ? "2d" : "3d";
            float[] j = new float[2];
            for (int k = 0; k < 2; k++)
            {
                bool interp = k == 1;
                using (new TimeSettingsScope(144, StepDt))
                {
                    var go = Spawn("body");
                    if (is2D)
                    {
                        var rb = go.AddComponent<Rigidbody2D>(); rb.gravityScale = 0f;
                        rb.interpolation = interp ? RigidbodyInterpolation2D.Interpolate : RigidbodyInterpolation2D.None;
                    }
                    else
                    {
                        var rb = go.AddComponent<Rigidbody>(); rb.useGravity = false;
                        rb.interpolation = interp ? RigidbodyInterpolation.Interpolate : RigidbodyInterpolation.None;
                    }
                    go.AddComponent<CorrectMover>().Speed = 5f;
                    var probe = go.AddComponent<PhysicsProbe>();
                    probe.Body3D = go.GetComponent<Rigidbody>();
                    probe.Body2D = go.GetComponent<Rigidbody2D>();
                    probe.Label = "jitter_" + dim + (interp ? "_interp" : "_none");
                    yield return SimSeconds(2f);
                    var res = probe.Finish();
                    j[k] = res.Jitter;
                    ScenarioLog.Emit("PHYS", "kind", "jitter_case", "dim", dim, "interp", interp ? "interpolate" : "none",
                        "jitter", res.Jitter, "speed", res.Speed);
                    UnityEngine.Object.Destroy(go);
                    yield return null;
                }
            }
            Assert.Greater(j[0], 0.3f, "detector check: a body without interpolation must show jitter at 144 fps / 50 Hz");
            Assert.Less(j[1], 0.05f, "interpolated body must be smooth");
        }

        // =============================================================== (3) corner / seam snagging

        const float Push = 4f;
        const float FloorLength = 20f;
        public static float MaxStuckSeconds = 0.1f;     // merged floor must not stall longer than this
        public static float MaxEscapeSeconds = 0.3f;    // and must free the box from the corner within this

        struct SeamResult { public float Stuck, Progress, Expected, Escape; }

        [Test]
        public void SeamAndCorner2D()
        {
            var prev = Physics2D.simulationMode;
            Physics2D.simulationMode = SimulationMode2D.Script;
            try
            {
                var tiles = Seam(true, false);
                var merged = Seam(true, true);
                Emit("2d", "tiles", tiles); Emit("2d", "merged", merged);
                Assert.LessOrEqual(merged.Stuck, MaxStuckSeconds, "composite floor snagged the box");
                Assert.LessOrEqual(merged.Escape, MaxEscapeSeconds, "box stuck in the corner of the composite floor");
            }
            finally { Physics2D.simulationMode = prev; }
        }

        [Test]
        public void SeamAndCorner3D()
        {
            var prev = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            try
            {
                var tiles = Seam(false, false);
                var merged = Seam(false, true);
                Emit("3d", "tiles", tiles); Emit("3d", "merged", merged);
                Assert.LessOrEqual(merged.Stuck, MaxStuckSeconds, "merged floor snagged the box");
                Assert.LessOrEqual(merged.Escape, MaxEscapeSeconds, "box stuck in the corner of the merged floor");
            }
            finally { Physics.simulationMode = prev; }
        }

        static void Emit(string dim, string floor, SeamResult r)
        {
            ScenarioLog.Emit("PHYS", "kind", "seam", "dim", dim, "floor", floor, "stuck", r.Stuck,
                "progress", r.Progress, "expected", r.Expected, "escape", r.Escape);
        }

        /// <summary>
        /// Floor top at y = 0 from x = 0 to FloorLength, a wall at x = FloorLength. A 0.9 m box is pushed at
        /// Push m/s (velocity set each step, the way a correct mover does). Stuck = time with vx below half the
        /// push before the corner; Escape = time to back 0.5 m out of the corner when the push reverses.
        /// </summary>
        SeamResult Seam(bool is2D, bool merged)
        {
            var root = Spawn("seam");
            BuildFloor(root, is2D, merged);
            Func<Vector2> pos; Func<float> vx; Action<float> push;
            var boxGo = Spawn("box");
            boxGo.transform.SetParent(root.transform, false);
            boxGo.transform.position = new Vector3(2f, 0.46f, 0f);
            if (is2D)
            {
                boxGo.AddComponent<BoxCollider2D>().size = new Vector2(0.9f, 0.9f);
                var rb = boxGo.AddComponent<Rigidbody2D>();
                rb.freezeRotation = true;
                pos = () => rb.position; vx = () => rb.linearVelocity.x;
                push = v => rb.linearVelocity = new Vector2(v, rb.linearVelocity.y);
                Physics2D.SyncTransforms();
            }
            else
            {
                boxGo.AddComponent<BoxCollider>().size = new Vector3(0.9f, 0.9f, 0.9f);
                var rb = boxGo.AddComponent<Rigidbody>();
                rb.constraints = RigidbodyConstraints.FreezeRotation | RigidbodyConstraints.FreezePositionZ;
                pos = () => new Vector2(rb.position.x, rb.position.y); vx = () => rb.linearVelocity.x;
                push = v => rb.linearVelocity = new Vector3(v, rb.linearVelocity.y, 0f);
                Physics.SyncTransforms();
            }
            Action sim = () => { if (is2D) Physics2D.Simulate(StepDt); else Physics.Simulate(StepDt); };
            string name = "seam_" + (is2D ? "2d" : "3d") + "_" + (merged ? "merged" : "tiles");
            var res = new SeamResult();
            using (var trace = new TraceWriter(name, "t", "phase", "x", "y", "vx"))
            {
                float t = 0f;
                for (int i = 0; i < 25; i++) { sim(); t += StepDt; }               // settle on the floor
                float x0 = pos().x, stuck = 0f;
                float cornerX = FloorLength - 0.45f - 2f;                           // stop measuring 2 m before the wall
                int guard = 0;
                while (pos().x < cornerX && guard++ < 1000)
                {
                    push(Push); sim(); t += StepDt;
                    if (vx() < 0.5f * Push) stuck += StepDt;
                    trace.Row(t, "A", pos().x, pos().y, vx());
                }
                res.Stuck = stuck; res.Progress = pos().x - x0; res.Expected = Push * guard * StepDt;
                for (int i = 0; i < 25; i++) { push(Push); sim(); t += StepDt; trace.Row(t, "B", pos().x, pos().y, vx()); } // into the wall
                float wallX = pos().x;
                float esc = 0f; int n = 0;
                while (wallX - pos().x < 0.5f && n++ < 100)
                {
                    push(-Push); sim(); t += StepDt; esc += StepDt;
                    trace.Row(t, "C", pos().x, pos().y, vx());
                }
                res.Escape = esc;
            }
            DestroyImmediate(root);
            return res;
        }

        static void BuildFloor(GameObject root, bool is2D, bool merged)
        {
            int n = Mathf.RoundToInt(FloorLength);
            if (is2D)
            {
                var floor = new GameObject("floor");
                floor.transform.SetParent(root.transform, false);
                if (merged)
                {
                    var frb = floor.AddComponent<Rigidbody2D>(); frb.bodyType = RigidbodyType2D.Static;
                    var comp = floor.AddComponent<CompositeCollider2D>();
                    comp.geometryType = CompositeCollider2D.GeometryType.Outlines;
                    for (int i = 0; i < n; i++) AddTile2D(floor, i, true);
                    AddWall2D(floor, true);
                    comp.GenerateGeometry();
                }
                else
                {
                    for (int i = 0; i < n; i++) AddTile2D(floor, i, false);
                    AddWall2D(floor, false);
                }
            }
            else
            {
                var floor = new GameObject("floor");
                floor.transform.SetParent(root.transform, false);
                if (merged)
                {
                    var b = floor.AddComponent<BoxCollider>();
                    b.center = new Vector3(FloorLength * 0.5f, -0.5f, 0f);
                    b.size = new Vector3(FloorLength, 1f, 2f);
                }
                else
                    for (int i = 0; i < n; i++)
                    {
                        var tile = new GameObject("tile" + i);
                        tile.transform.SetParent(floor.transform, false);
                        var b = tile.AddComponent<BoxCollider>();
                        b.center = new Vector3(i + 0.5f, -0.5f, 0f);
                        b.size = new Vector3(1f, 1f, 2f);
                    }
                var wall = floor.AddComponent<BoxCollider>();
                wall.center = new Vector3(FloorLength + 0.5f, 1.5f, 0f);
                wall.size = new Vector3(1f, 4f, 2f);
            }
        }

        static void AddTile2D(GameObject floor, int i, bool merge)
        {
            var c = floor.AddComponent<BoxCollider2D>();
            c.offset = new Vector2(i + 0.5f, -0.5f); c.size = new Vector2(1f, 1f);
            if (merge) c.compositeOperation = Collider2D.CompositeOperation.Merge;
        }

        static void AddWall2D(GameObject floor, bool merge)
        {
            var c = floor.AddComponent<BoxCollider2D>();
            c.offset = new Vector2(FloorLength + 0.5f, 1.5f); c.size = new Vector2(1f, 4f);
            if (merge) c.compositeOperation = Collider2D.CompositeOperation.Merge;
        }
    }
}
