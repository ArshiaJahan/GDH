using System;
using System.Collections.Generic;

namespace Harness.Movement
{
    /// <summary>
    /// Arc metrics from a trace of (t, x, y, vx, vy, grounded) samples. scripts/analyze_arcs.py implements the same
    /// algorithm on the CSV; keep them in step. Missing metrics are NaN.
    /// </summary>
    public static class MovementMetrics
    {
        public struct Sample
        {
            public float T, X, Y, Vx, Vy; public bool Grounded;
            public Sample(float t, float x, float y, float vx, float vy, bool grounded) { T = t; X = x; Y = y; Vx = vx; Vy = vy; Grounded = grounded; }
        }

        public struct Result
        {
            public float ApexH, TApex, Hang, AccelT95, StopDist;
            public bool HasJump => !float.IsNaN(ApexH);
            public bool HasRun => !float.IsNaN(AccelT95);
        }

        public const float LaunchSpeed = 0.5f;   // vy above this on leaving the ground = a jump, not a step off a ledge
        public const float RestSpeed = 0.01f;
        public const float HangFraction = 0.9f;

        public static Result Compute(IList<Sample> s)
        {
            var r = new Result { ApexH = float.NaN, TApex = float.NaN, Hang = float.NaN, AccelT95 = float.NaN, StopDist = float.NaN };
            Jump(s, ref r);
            Run(s, ref r);
            return r;
        }

        static void Jump(IList<Sample> s, ref Result r)
        {
            int n = s.Count, i = -1;
            for (int k = 1; k < n; k++)
                if (s[k - 1].Grounded && !s[k].Grounded && s[k].Vy > LaunchSpeed) { i = k; break; }
            if (i < 0) return;
            float y0 = s[i - 1].Y, t0 = s[i - 1].T;
            int j = -1;
            for (int k = i + 1; k < n; k++) if (s[k].Vy <= 0f) { j = k; break; }
            if (j < 0) return;                       // trace ended before the apex
            Sample a = s[j - 1], b = s[j];
            float tau = (b.T - a.T) * a.Vy / (a.Vy - b.Vy);   // vy is linear inside a step
            float tCross = a.T + tau;
            float apexY = a.Y + a.Vy * tau * 0.5f;
            r.ApexH = apexY - y0;
            r.TApex = tCross - t0;
            if (r.ApexH <= 0f) return;
            float level = y0 + HangFraction * r.ApexH;
            float tUp = float.NaN, tDown = float.NaN;
            for (int k = i; k < j && float.IsNaN(tUp); k++)
                if (s[k].Y >= level) tUp = Cross(s[k - 1], s[k], level);
            for (int k = j; k < n && float.IsNaN(tDown); k++)
                if (s[k].Y < level) tDown = Cross(s[k - 1], s[k], level);
            if (!float.IsNaN(tUp) && !float.IsNaN(tDown)) r.Hang = tDown - tUp;
        }

        static float Cross(Sample a, Sample b, float level)
        {
            float d = b.Y - a.Y;
            return Math.Abs(d) < 1e-9f ? b.T : a.T + (b.T - a.T) * (level - a.Y) / d;
        }

        static void Run(IList<Sample> s, ref Result r)
        {
            int n = s.Count;
            float smax = 0f;
            for (int k = 0; k < n; k++) smax = Math.Max(smax, Math.Abs(s[k].Vx));
            if (smax < 0.1f) return;
            int a = -1;
            for (int k = 0; k < n; k++) if (Math.Abs(s[k].Vx) > RestSpeed) { a = k; break; }
            if (a < 1) return;
            float tStart = s[a - 1].T;
            float level = 0.95f * smax;
            for (int k = a; k < n; k++)
            {
                float sp = Math.Abs(s[k].Vx);
                if (sp >= level)
                {
                    float sp0 = Math.Abs(s[k - 1].Vx);
                    float tc = sp - sp0 < 1e-9f ? s[k].T : s[k - 1].T + (s[k].T - s[k - 1].T) * (level - sp0) / (sp - sp0);
                    r.AccelT95 = tc - tStart;
                    break;
                }
            }
            float plateau = 0.999f * smax;
            int p = -1;
            for (int k = 0; k < n; k++) if (Math.Abs(s[k].Vx) >= plateau) { p = k; break; }
            if (p < 0) return;
            int q = p;
            while (q + 1 < n && Math.Abs(s[q + 1].Vx) >= plateau) q++;
            for (int k = q + 1; k < n; k++)
                if (Math.Abs(s[k].Vx) <= RestSpeed) { r.StopDist = Math.Abs(s[k].X - s[q].X); break; }
        }
    }
}
