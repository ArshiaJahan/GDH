// SAMPLE with a PLANTED bug (pure logic, so it is reproduced with an EditMode test; no scene needed).
// Reported symptom: "when two hits land in the same frame my combo jumps by 3 instead of 2".
//
// To apply the fix for the demo, remove the two slashes in front of the next line.
//#define HARNESS_REPRO_FIX
namespace Harness.Repro.Sample
{
    public sealed class ComboCounter
    {
        int lastFrame = -1;

        public int Count { get; private set; }
        public int LastFrame => lastFrame;

        public void Register(int frame)
        {
#if HARNESS_REPRO_FIX
            Count += 1;
#else
            // BUG: the second hit of a frame is counted twice (a leftover "burst bonus").
            Count += frame == lastFrame ? 2 : 1;
#endif
            lastFrame = frame;
        }
    }
}
