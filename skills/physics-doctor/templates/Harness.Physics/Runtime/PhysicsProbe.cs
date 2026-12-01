using System;
using System.Collections.Generic;
using UnityEngine;
using Harness.Scenario;

namespace Harness.PhysDoctor
{
    /// <summary>
    /// Records, once per rendered frame (LateUpdate), the position the camera would see (the visual transform)
    /// next to the position the physics engine holds (Rigidbody.position). Writes a CSV through TraceWriter
    /// (t, render_x/y/z, physics_x/y/z) and computes the jitter metric: RMS of the second difference of the
    /// rendered position along the motion axis, normalised by speed. 0 is smooth; about 1 means the object
    /// stalls and jumps. Add it to the GameObject that has the Rigidbody (or set Visual to the rendered child).
    /// The same metric is computed by scripts/jitter_report.py from the CSV.
    /// </summary>
    public sealed class PhysicsProbe : MonoBehaviour
    {
        public Rigidbody Body3D;
        public Rigidbody2D Body2D;
        public Transform Visual;          // default: this transform
        public string Label = "probe";
        public float SkipSeconds = 0.2f;  // ignore the settle period
        public bool WriteTrace = true;

        public struct JitterResult
        {
            public string Axis;
            public int Frames;
            public float Speed;   // mean |velocity| of the rendered position along Axis (units per second)
            public float Jitter;  // see class summary; NaN when the object did not move
        }

        TraceWriter trace;
        readonly List<float> ts = new List<float>();
        readonly List<float> rx = new List<float>();
        readonly List<float> ry = new List<float>();
        readonly List<float> rz = new List<float>();
        bool finished;

        public int Frames { get { return ts.Count; } }

        void OnEnable()
        {
            if (WriteTrace && trace == null)
                trace = new TraceWriter("physics_" + Label.Replace(" ", "_"), "t",
                    "render_x", "render_y", "render_z", "physics_x", "physics_y", "physics_z");
        }

        void LateUpdate()
        {
            if (finished) return;
            Transform v = Visual != null ? Visual : transform;
            Vector3 r = v.position;
            Vector3 p = r;
            if (Body3D != null) p = Body3D.position;
            else if (Body2D != null) p = new Vector3(Body2D.position.x, Body2D.position.y, r.z);
            ts.Add(Time.time);
            rx.Add(r.x); ry.Add(r.y); rz.Add(r.z);
            if (trace != null) trace.Row(Time.time, r.x, r.y, r.z, p.x, p.y, p.z);
        }

        /// <summary>Stop recording, emit "[PHYS] kind=jitter ..." and close the CSV. Safe to call twice.</summary>
        public JitterResult Finish()
        {
            finished = true;
            if (trace != null) { trace.Dispose(); trace = null; }
            JitterResult best = default(JitterResult);
            best.Axis = "x"; best.Jitter = float.NaN;
            float bestTravel = -1f;
            var axes = new[] { Tuple.Create("x", rx), Tuple.Create("y", ry), Tuple.Create("z", rz) };
            foreach (var a in axes)
            {
                float travel = Travel(a.Item2);
                if (travel <= bestTravel) continue;
                bestTravel = travel;
                float speed;
                float j = Jitter(ts, a.Item2, SkipSeconds, out speed);
                best = new JitterResult { Axis = a.Item1, Frames = ts.Count, Speed = speed, Jitter = j };
            }
            ScenarioLog.Emit("PHYS", "kind", "jitter", "name", Label, "axis", best.Axis, "frames", best.Frames,
                "speed", best.Speed, "jitter", best.Jitter);
            return best;
        }

        void OnDestroy()
        {
            if (trace != null) { trace.Dispose(); trace = null; }
        }

        static float Travel(List<float> v)
        {
            if (v.Count == 0) return 0f;
            float lo = v[0], hi = v[0];
            for (int i = 1; i < v.Count; i++) { if (v[i] < lo) lo = v[i]; if (v[i] > hi) hi = v[i]; }
            return hi - lo;
        }

        /// <summary>
        /// v_i = (x_i - x_(i-1)) / (t_i - t_(i-1)); jitter = rms(v_(i+1) - v_i) / mean(|v|).
        /// Identical to scripts/jitter_report.py. Returns NaN when there are fewer than 4 usable samples or no motion.
        /// </summary>
        public static float Jitter(IList<float> t, IList<float> x, float skipSeconds, out float meanSpeed)
        {
            meanSpeed = 0f;
            var tt = new List<float>();
            var xx = new List<float>();
            float t0 = t.Count > 0 ? t[0] : 0f;
            for (int i = 0; i < t.Count; i++)
            {
                if (t[i] - t0 < skipSeconds) continue;
                if (tt.Count > 0 && t[i] <= tt[tt.Count - 1]) continue;
                tt.Add(t[i]); xx.Add(x[i]);
            }
            if (tt.Count < 4) return float.NaN;
            var v = new double[tt.Count - 1];
            double sumAbs = 0;
            for (int i = 1; i < tt.Count; i++)
            {
                v[i - 1] = (xx[i] - xx[i - 1]) / (double)(tt[i] - tt[i - 1]);
                sumAbs += Math.Abs(v[i - 1]);
            }
            double mean = sumAbs / v.Length;
            meanSpeed = (float)mean;
            if (mean < 1e-9) return float.NaN;
            double sq = 0;
            for (int i = 0; i < v.Length - 1; i++) { double d = v[i + 1] - v[i]; sq += d * d; }
            return (float)(Math.Sqrt(sq / (v.Length - 1)) / mean);
        }
    }
}
