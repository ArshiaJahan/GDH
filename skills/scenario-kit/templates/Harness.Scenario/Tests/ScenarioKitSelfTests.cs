using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Harness.Scenario.Tests
{
    /// <summary>
    /// Proves the kit itself: same seed + same InputTimeline => same StateHash; the frame-rate matrix runs; edges and
    /// formats behave. Also a worked example of a scenario test.
    /// </summary>
    public class ScenarioKitSelfTests : ScenarioFixture
    {
        const string Script = "0 axis move 1; 0.5 tap jump hold=0.1; 1.0 axis move -1; 1.5 axis move 0";

        // The "game": integrates position from the timeline each frame, with seeded wobble. Returns the end hash.
        IEnumerator Simulate(uint seed, int fps, float seconds, TraceWriter trace, Vector3[] endPos, string[] endHash)
        {
            var rng = new ScenarioRng(seed);
            var timeline = InputTimeline.Parse(Script);
            var hash = StateHash.Create();
            var pos = Vector3.zero;
            float t = 0f;
            yield return null; // warm-up frame so captureFramerate is in effect
            int frames = Mathf.RoundToInt(seconds * fps);
            for (int i = 0; i < frames; i++)
            {
                float dt = Time.deltaTime;
                timeline.Apply(t);
                pos.x += timeline.Axis("move") * 2f * dt;
                if (timeline.ButtonDown("jump")) pos.y += 1f;
                pos.z += rng.Range(-0.001f, 0.001f);
                t += dt;
                hash.Add(i);
                hash.Add(pos);
                if (trace != null) trace.Row(i, t, pos.x, pos.y, pos.z);
                yield return null;
            }
            endPos[0] = pos;
            endHash[0] = hash.Hex;
        }

        [UnityTest]
        public IEnumerator SameSeedSameInput_SameStateHash()
        {
            UseTime(60);
            var p1 = new Vector3[1]; var h1 = new string[1];
            var p2 = new Vector3[1]; var h2 = new string[1];
            yield return Simulate(Seed, 60, 2f, null, p1, h1);
            yield return Simulate(Seed, 60, 2f, null, p2, h2);
            ScenarioLog.Emit("SCN", "case", "same_seed", "hash_a", h1[0], "hash_b", h2[0]);
            Assert.AreEqual(h1[0], h2[0], "same seed + same timeline must give the same hash");
            Assert.AreEqual(16, h1[0].Length);
        }

        [UnityTest]
        public IEnumerator DifferentSeed_DifferentStateHash()
        {
            UseTime(60);
            var p1 = new Vector3[1]; var h1 = new string[1];
            var p2 = new Vector3[1]; var h2 = new string[1];
            yield return Simulate(1, 60, 1f, null, p1, h1);
            yield return Simulate(2, 60, 1f, null, p2, h2);
            Assert.AreNotEqual(h1[0], h2[0]);
        }

        [UnityTest]
        public IEnumerator FrameRateMatrix_TraceRowsAndDistance([Values(30, 60, 144)] int fps)
        {
            UseTime(fps);
            var pos = new Vector3[1]; var hash = new string[1];
            string tracePath;
            using (var trace = new TraceWriter("matrix_" + fps, "frame", "t", "x", "y", "z"))
            {
                tracePath = trace.Path;
                yield return Simulate(Seed, fps, 1.5f, trace, pos, hash);
            }
            // move=1 for 1.0 s then -1 for 0.5 s at speed 2 => x = 1.0 regardless of frame rate (within a frame of error).
            Assert.AreEqual(1.0f, pos[0].x, 6f / fps + 1e-3f, "x at " + fps + " fps");
            Assert.AreEqual(1.0f, pos[0].y, 1e-4f, "one jump edge");
            string[] rows = File.ReadAllLines(tracePath);
            Assert.AreEqual(1 + Mathf.RoundToInt(1.5f * fps), rows.Length, "header + one row per frame");
            ScenarioLog.Emit("SCN", "case", "matrix", "fps", fps, "x", pos[0].x, "frames", rows.Length - 1);
        }

        [UnityTest]
        public IEnumerator SimSecondsAdvancesSimulatedTime()
        {
            UseTime(30);
            yield return null;
            float start = Time.time;
            yield return SimSeconds(1f);
            Assert.AreEqual(1f, Time.time - start, 1f / 30f + 1e-3f);
        }

        [UnityTest]
        public IEnumerator SpawnAndFixed()
        {
            var go = Spawn("probe", typeof(Rigidbody));
            Assert.AreEqual(TestScene, go.scene);
            Assert.IsNotNull(go.GetComponent<Rigidbody>());
            float before = Time.fixedTime;
            yield return Fixed(3);
            Assert.Greater(Time.fixedTime, before);
        }

        [Test]
        public void InputTimeline_Edges()
        {
            var tl = InputTimeline.Parse("0.5 press jump\n# comment\n1.0 release jump; 2 tap fire hold=0.2; 0 axis move 0.5");
            Assert.AreEqual(2.2f, tl.Duration, 1e-5f);
            tl.Apply(0f);
            Assert.AreEqual(0.5f, tl.Axis("move"));
            Assert.IsFalse(tl.Button("jump"));
            tl.Apply(0.5f);
            Assert.IsTrue(tl.Button("jump")); Assert.IsTrue(tl.ButtonDown("jump")); Assert.IsFalse(tl.ButtonUp("jump"));
            tl.Apply(0.6f);
            Assert.IsTrue(tl.Button("jump")); Assert.IsFalse(tl.ButtonDown("jump"));
            tl.Apply(1.0f);
            Assert.IsFalse(tl.Button("jump")); Assert.IsTrue(tl.ButtonUp("jump"));
            tl.Apply(2.05f);
            Assert.IsTrue(tl.Button("fire"));
            tl.Apply(2.3f);
            Assert.IsFalse(tl.Button("fire"));
            Assert.AreEqual(0f, tl.Axis("never_set"));
            tl.Reset();
            tl.Apply(0.5f);
            Assert.IsTrue(tl.ButtonDown("jump"));
            Assert.Throws<System.FormatException>(() => InputTimeline.Parse("1 hop jump"));
        }

        [Test]
        public void ScenarioLog_LineFormat()
        {
            string line = ScenarioLog.Line("T", "i", 3, "f", 0.5f, "b", true, "v", new Vector3(1f, 2.5f, 0f), "s", "a b", "n", -0f);
            Assert.AreEqual("[T] i=3 f=0.5 b=1 v=1,2.5,0 s=\"a b\" n=0", line);
            Assert.Throws<System.ArgumentException>(() => ScenarioLog.Line("T", "odd"));
        }

        [Test]
        public void ScenarioRng_IsDeterministicAndInRange()
        {
            var a = new ScenarioRng(7); var b = new ScenarioRng(7);
            for (int i = 0; i < 200; i++)
            {
                Assert.AreEqual(a.NextUInt(), b.NextUInt());
            }
            var r = new ScenarioRng(9);
            for (int i = 0; i < 500; i++)
            {
                float v = r.Value(); Assert.That(v >= 0f && v < 1f);
                int n = r.Range(-3, 4); Assert.That(n >= -3 && n < 4);
                float f = r.Range(2f, 5f); Assert.That(f >= 2f && f < 5f);
            }
            Assert.AreEqual(9u, r.Seed);
        }

        [Test]
        public void StateHash_QuantisesAndIsOrderSensitive()
        {
            var a = StateHash.Create(); a.Add(1.00001f); a.Add(2);
            var b = StateHash.Create(); b.Add(1.00002f); b.Add(2);
            var c = StateHash.Create(); c.Add(2); c.Add(1.00001f);
            Assert.AreEqual(a.Hex, b.Hex);
            Assert.AreNotEqual(a.Hex, c.Hex);
            Assert.AreEqual(16, a.Hex.Length);
        }

        [Test]
        public void TimeSettingsScope_RestoresValues()
        {
            int cap = Time.captureFramerate; float fx = Time.fixedDeltaTime; float ts = Time.timeScale;
            using (new TimeSettingsScope(30, 0.01f, 0.5f))
            {
                Assert.AreEqual(30, Time.captureFramerate);
                Assert.AreEqual(0.01f, Time.fixedDeltaTime, 1e-6f);
                Assert.AreEqual(0.5f, Time.timeScale, 1e-6f);
            }
            Assert.AreEqual(cap, Time.captureFramerate);
            Assert.AreEqual(fx, Time.fixedDeltaTime, 1e-6f);
            Assert.AreEqual(ts, Time.timeScale, 1e-6f);
        }
    }
}
