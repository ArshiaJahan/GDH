using System;
using UnityEngine;

namespace Harness.Scenario
{
    /// <summary>
    /// FNV-1a 64-bit, order sensitive. Floats are quantised first so tiny float noise does not change the hash.
    /// Always start from StateHash.Create() (a default struct has no offset basis). It is a struct: keep it in a
    /// local variable and call Add on that variable, do not pass copies around.
    /// </summary>
    public struct StateHash
    {
        const ulong Offset = 14695981039346656037UL;
        const ulong Prime = 1099511628211UL;

        ulong value;
        bool started;

        public static StateHash Create() => new StateHash { value = Offset, started = true };

        public ulong Value => started ? value : Offset;
        public string Hex => Value.ToString("x16");

        void Byte(byte b)
        {
            if (!started) { value = Offset; started = true; }
            value ^= b;
            value *= Prime;
        }

        void Long(long v)
        {
            for (int i = 0; i < 8; i++) Byte((byte)(v >> (8 * i)));
        }

        public void Add(int v) { Byte(1); Long(v); }
        public void Add(bool v) { Byte(2); Byte(v ? (byte)1 : (byte)0); }

        public void Add(string v)
        {
            Byte(3);
            if (v == null) { Long(-1); return; }
            Long(v.Length);
            foreach (char c in v) { Byte((byte)c); Byte((byte)(c >> 8)); }
        }

        public void Add(float v, float quantum = 1e-4f)
        {
            Byte(4);
            if (float.IsNaN(v)) { Long(long.MinValue); return; }
            if (float.IsPositiveInfinity(v)) { Long(long.MaxValue); return; }
            if (float.IsNegativeInfinity(v)) { Long(long.MinValue + 1); return; }
            double q = quantum > 0f ? quantum : 1e-4;
            Long((long)Math.Round(v / q));
        }

        public void Add(Vector2 v, float quantum = 1e-4f) { Add(v.x, quantum); Add(v.y, quantum); }
        public void Add(Vector3 v, float quantum = 1e-4f) { Add(v.x, quantum); Add(v.y, quantum); Add(v.z, quantum); }
    }
}
