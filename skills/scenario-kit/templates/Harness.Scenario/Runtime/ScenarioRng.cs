namespace Harness.Scenario
{
    /// <summary>Deterministic RNG (xorshift32 on a hashed seed), identical on every platform. Not for cryptography.</summary>
    public sealed class ScenarioRng
    {
        uint state;

        public uint Seed { get; }

        public ScenarioRng(uint seed)
        {
            Seed = seed;
            uint x = seed + 0x9E3779B9u; // spread small seeds
            x = (x ^ (x >> 16)) * 0x85EBCA6Bu;
            x = (x ^ (x >> 13)) * 0xC2B2AE35u;
            x ^= x >> 16;
            state = x == 0 ? 0x6E624EB7u : x;
        }

        public uint NextUInt()
        {
            uint x = state;
            x ^= x << 13;
            x ^= x >> 17;
            x ^= x << 5;
            state = x;
            return x;
        }

        /// <summary>[0, 1)</summary>
        public float Value() => (NextUInt() >> 8) * (1f / 16777216f);

        /// <summary>[min, max)</summary>
        public float Range(float min, float max) => min + (max - min) * Value();

        /// <summary>[min, maxExclusive); returns min when maxExclusive &lt;= min.</summary>
        public int Range(int min, int maxExclusive)
        {
            if (maxExclusive <= min) return min;
            ulong span = (ulong)((long)maxExclusive - min);
            return (int)(min + (long)(((ulong)NextUInt() * span) >> 32));
        }
    }
}
