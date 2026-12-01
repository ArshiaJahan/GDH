// SAMPLE with a PLANTED bug, used by the bug-repro skill to demonstrate red-then-green.
// Reported symptom: "on my 144 Hz monitor the dash fires again before its 1 second cooldown is over".
// Delete the whole Runtime/Sample folder (and Tests/ReproPlayModeTest.cs, Tests/ReproEditModeTest.cs) once you
// have copied the pattern into your own game.
//
// To apply the fix for the demo, remove the two slashes in front of the next line.
//#define HARNESS_REPRO_FIX
using UnityEngine;

namespace Harness.Repro.Sample
{
    public sealed class CooldownAbility : MonoBehaviour
    {
        public float cooldownSeconds = 1f;
        public int FireCount { get; private set; }

        int framesLeft;      // used by the buggy version
        float secondsLeft;   // used by the fixed version

        public bool IsReady
        {
            get
            {
#if HARNESS_REPRO_FIX
                return secondsLeft <= 0f;
#else
                return framesLeft <= 0;
#endif
            }
        }

        public bool TryFire()
        {
            if (!IsReady) return false;
            FireCount++;
            secondsLeft = cooldownSeconds;
            framesLeft = Mathf.RoundToInt(cooldownSeconds * 60f);   // BUG: assumes the game runs at 60 fps
            return true;
        }

        void Update()
        {
#if HARNESS_REPRO_FIX
            if (secondsLeft > 0f) secondsLeft -= Time.deltaTime;
#else
            if (framesLeft > 0) framesLeft--;                        // BUG: counts frames, not seconds
#endif
        }
    }
}
