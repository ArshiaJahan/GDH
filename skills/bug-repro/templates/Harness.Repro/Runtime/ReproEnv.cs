using System;
using System.Globalization;

namespace Harness.Repro
{
    /// <summary>
    /// Knobs for repro tests, read from environment variables with defaults, so scripts/repro_matrix.sh can vary
    /// one factor per Unity run without editing the test:
    ///   REPRO_SEED       ScenarioRng seed (default 12345)
    ///   REPRO_FPS        simulated frame rate via Time.captureFramerate (default: the test's own value)
    ///   REPRO_TIMESCALE  Time.timeScale (default 1)
    ///   REPRO_ROUND      the round number, only echoed into the [REPRO] log line
    /// Add your own (REPRO_ORDER, REPRO_STATE ...) the same way.
    /// </summary>
    public static class ReproEnv
    {
        public static int Int(string name, int fallback)
        {
            string v = Environment.GetEnvironmentVariable(name);
            return !string.IsNullOrEmpty(v) && int.TryParse(v, NumberStyles.Integer, CultureInfo.InvariantCulture, out int r) ? r : fallback;
        }

        public static float Float(string name, float fallback)
        {
            string v = Environment.GetEnvironmentVariable(name);
            return !string.IsNullOrEmpty(v) && float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out float r) ? r : fallback;
        }

        public static string Str(string name, string fallback)
        {
            string v = Environment.GetEnvironmentVariable(name);
            return string.IsNullOrEmpty(v) ? fallback : v;
        }
    }
}
