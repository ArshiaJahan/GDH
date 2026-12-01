using Harness.Repro;
using Harness.Repro.Sample;
using Harness.Scenario;
using NUnit.Framework;

namespace Harness.Repro.Tests
{
    /// <summary>
    /// EditMode repro template for PURE LOGIC bugs (no MonoBehaviour, no time, no scene): the fastest kind of repro.
    /// Report: "when two hits land in the same frame my combo jumps by 3 instead of 2".
    /// Shrunk form: the seeded random frame number is irrelevant to the bug, so a shrunk test would use a constant;
    /// it is kept here to show where REPRO_SEED enters.
    /// </summary>
    [TestFixture, Category("Repro")]
    public class ReproEditModeTest
    {
        [Test]
        public void ComboCounter_TwoHitsInOneFrame_CountsTwo()
        {
            // Sample only: it is red on purpose (planted bug), so it stays skipped unless REPRO_SAMPLE=1.
            // Remove this line in your own repro tests.
            if (ReproEnv.Int("REPRO_SAMPLE", 0) == 0) Assert.Ignore("bug-repro sample; set REPRO_SAMPLE=1 to run it");
            int seed = ReproEnv.Int("REPRO_SEED", 12345);
            int round = ReproEnv.Int("REPRO_ROUND", 1);
            var rng = new ScenarioRng((uint)seed);
            int frame = rng.Range(0, 1000);

            var combo = new ComboCounter();
            combo.Register(frame);
            combo.Register(frame);

            ScenarioLog.Emit("REPRO", "round", round, "seed", seed, "fps", 0, "result", combo.Count == 2 ? "green" : "red");

            Assert.AreEqual(2, combo.Count,
                "combo count wrong after two hits in one frame (frame " + frame + "): expected 2, got " + combo.Count);
        }
    }
}
