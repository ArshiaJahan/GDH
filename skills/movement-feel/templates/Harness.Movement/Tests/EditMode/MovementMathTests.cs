using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Harness.Movement.Tests
{
    public class MovementMathTests
    {
        [Test]
        public void Spec_DerivesGravityAndJumpSpeed()
        {
            var s = MovementSpec.CreateDefault();
            s.jumpHeight = 4f; s.timeToApex = 0.5f;
            Assert.AreEqual(32f, s.Gravity, 1e-4f);
            Assert.AreEqual(16f, s.JumpSpeed, 1e-4f);
            // v0^2 / (2g) must give back H
            Assert.AreEqual(4f, s.JumpSpeed * s.JumpSpeed / (2f * s.Gravity), 1e-4f);
            s.releaseCut = 0.5f;
            Assert.AreEqual(1f, s.MinJumpHeight, 1e-4f);
            Object.DestroyImmediate(s);
        }

        [Test]
        public void SpecJson_MentionsEveryTarget()
        {
            var s = MovementSpec.CreateDefault();
            string j = s.ToSpecJson();
            foreach (string k in new[] { "apex_h", "t_apex", "accel_t95", "stop_dist", "max_spread_pct" }) StringAssert.Contains(k, j);
            Object.DestroyImmediate(s);
        }

        [Test]
        public void Metrics_ExactParabola()
        {
            // H=3, T=0.4 -> g=37.5, v0=15 sampled every 0.02 (end-of-step values, exact integration)
            float g = 37.5f, v0 = 15f, dt = 0.02f;
            var list = new List<MovementMetrics.Sample> { new MovementMetrics.Sample(0, 0, 0, 0, 0, true) };
            float y = 0, vy = v0;
            for (int k = 1; k <= 60; k++)
            {
                float vn = vy - g * dt;
                y += (vy + vn) * 0.5f * dt;
                vy = vn;
                list.Add(new MovementMetrics.Sample(k * dt, 0, y, 0, vy, false));
            }
            var r = MovementMetrics.Compute(list);
            Assert.AreEqual(3f, r.ApexH, 0.01f);
            Assert.AreEqual(0.4f, r.TApex, 0.002f);
            Assert.AreEqual(2f * 0.4f * Mathf.Sqrt(0.1f), r.Hang, 0.03f);
        }

        [Test]
        public void Metrics_RunRamp()
        {
            // 0.2 s up to 8 m/s, plateau, 0.1 s down; samples every 0.02
            var list = new List<MovementMetrics.Sample>();
            float x = 0, vx = 0, dt = 0.02f;
            for (int k = 0; k < 120; k++)
            {
                float vn = k < 10 ? Mathf.MoveTowards(vx, 8f, 8f / 0.2f * dt) : (k < 60 ? 8f : Mathf.MoveTowards(vx, 0f, 8f / 0.1f * dt));
                if (k >= 10 && k < 60) vn = 8f;
                x += (vx + vn) * 0.5f * dt; vx = vn;
                list.Add(new MovementMetrics.Sample((k + 1) * dt, x, 0, vx, 0, true));
            }
            list.Insert(0, new MovementMetrics.Sample(0, 0, 0, 0, 0, true));
            var r = MovementMetrics.Compute(list);
            Assert.AreEqual(0.19f, r.AccelT95, 0.005f);
            Assert.AreEqual(0.4f, r.StopDist, 0.01f);
        }

        [Test]
        public void Metrics_LedgeDropIsNotAJump()
        {
            var list = new List<MovementMetrics.Sample>
            {
                new MovementMetrics.Sample(0, 0, 0, 0, 0, true),
                new MovementMetrics.Sample(0.02f, 0, 0, 0, -0.7f, false),
                new MovementMetrics.Sample(0.04f, 0, -0.02f, 0, -1.5f, false),
            };
            Assert.IsFalse(MovementMetrics.Compute(list).HasJump);
        }
    }
}
