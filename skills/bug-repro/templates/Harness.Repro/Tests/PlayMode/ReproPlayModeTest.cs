using System.Collections;
using Harness.Repro;
using Harness.Repro.Sample;
using Harness.Scenario;
using Harness.Scenario.Tests;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Harness.Repro.Tests
{
    /// <summary>
    /// PlayMode repro template: fixed seed, simulated frame rate, nothing time-dependent left to chance.
    /// Report: "the ability fires again before its 1 s cooldown ends on my 144 Hz monitor".
    /// The test is red while the bug exists and the failure message is the SIGNATURE that
    /// check_signature.py matches ("fired again .* cooldown is").
    /// Round history: round 1 (REPRO_FPS=60) passed = did not reproduce; round 2 (144) failed = reproduced.
    /// Setup problems use a different message prefix ("setup:") so they can never be mistaken for the bug.
    /// </summary>
    [TestFixture, Category("Repro")]
    public class ReproPlayModeTest : ScenarioFixture
    {
        public ReproPlayModeTest()
        {
            Seed = (uint)ReproEnv.Int("REPRO_SEED", 12345);
        }

        [UnityTest]
        public IEnumerator Ability_DoesNotFireAgain_BeforeCooldownEnds()
        {
            // Sample only: it is red on purpose (planted bug), so it stays skipped unless REPRO_SAMPLE=1.
            // Remove this line in your own repro tests.
            if (ReproEnv.Int("REPRO_SAMPLE", 0) == 0) Assert.Ignore("bug-repro sample; set REPRO_SAMPLE=1 to run it");
            int fps = ReproEnv.Int("REPRO_FPS", 144);
            float timeScale = ReproEnv.Float("REPRO_TIMESCALE", 1f);
            int round = ReproEnv.Int("REPRO_ROUND", 1);
            const float cooldown = 1f;
            const float probeAfter = 0.5f;   // well inside the cooldown

            UseTime(fps, 0f, timeScale);     // Time.captureFramerate = fps: deterministic delta, restored at teardown

            var go = Spawn("Ability", typeof(CooldownAbility));
            var ability = go.GetComponent<CooldownAbility>();
            ability.cooldownSeconds = cooldown;
            yield return null;

            int warmupFrames = Rng.Range(0, 5);              // seeded: the same frames for the same REPRO_SEED
            for (int i = 0; i < warmupFrames; i++) yield return null;

            Assert.IsTrue(ability.TryFire(), "setup: the first TryFire must succeed");   // not the bug: different text
            float firedAt = Time.time;

            yield return SimSeconds(probeAfter);
            bool firedAgain = ability.TryFire();
            float elapsed = Time.time - firedAt;

            ScenarioLog.Emit("REPRO", "round", round, "seed", (int)Seed, "fps", fps, "result", firedAgain ? "red" : "green");

            Assert.IsFalse(firedAgain,
                string.Format(System.Globalization.CultureInfo.InvariantCulture,
                    "ability fired again {0:0.00}s after firing, cooldown is {1:0.00}s (fps={2} timeScale={3})",
                    elapsed, cooldown, fps, timeScale));
        }
    }
}
