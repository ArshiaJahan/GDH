using Harness.Scenario;
using UnityEngine;

namespace Harness.Movement
{
    /// <summary>What the motor needs from input. Sampled once per physics step.</summary>
    public interface IMoveInput
    {
        /// <summary>-1..1.</summary>
        float Horizontal { get; }
        bool JumpHeld { get; }
        /// <summary>True once per press (latched until read). Implementations latch in Update so no press is lost.</summary>
        bool ConsumeJumpPressed();
    }

    /// <summary>Anything the MovementProbe can sample for velocity and grounded state.</summary>
    public interface IMotionSource
    {
        Vector2 Velocity { get; }
        bool Grounded { get; }
    }

    /// <summary>Hand-driven input: set fields from a test, or call Press()/Release().</summary>
    public sealed class ScriptedMoveInput : IMoveInput
    {
        bool latch;
        public float Horizontal { get; set; }
        public bool JumpHeld { get; set; }
        public void Press() { JumpHeld = true; latch = true; }
        public void Release() { JumpHeld = false; }
        public bool ConsumeJumpPressed() { bool b = latch; latch = false; return b; }
    }

    /// <summary>
    /// Adapter from the Scenario Kit's InputTimeline. Names: axis "move" (or buttons "left"/"right") and button "jump".
    /// Call Tick(t) once per physics step (TimelineInputDriver does it) so inputs land on step boundaries and results do
    /// not depend on the render frame rate.
    /// </summary>
    public sealed class TimelineMoveInput : IMoveInput
    {
        readonly InputTimeline timeline;
        readonly string axis, left, right, jump;
        bool latch;

        public TimelineMoveInput(InputTimeline timeline, string axis = "move", string jump = "jump", string left = "left", string right = "right")
        {
            this.timeline = timeline;
            this.axis = axis; this.jump = jump; this.left = left; this.right = right;
        }

        public void Tick(float t)
        {
            timeline.Apply(t);
            if (timeline.ButtonDown(jump)) latch = true;
        }

        public float Horizontal
        {
            get
            {
                float a = timeline.Axis(axis);
                if (a != 0f) return a;
                return (timeline.Button(right) ? 1f : 0f) - (timeline.Button(left) ? 1f : 0f);
            }
        }
        public bool JumpHeld => timeline.Button(jump);
        public bool ConsumeJumpPressed() { bool b = latch; latch = false; return b; }
    }

    /// <summary>
    /// Feeds a TimelineMoveInput from the physics clock (script times are seconds since this component enabled) and
    /// assigns it to the motor. Runs before the motor in each FixedUpdate.
    /// </summary>
    [DefaultExecutionOrder(-100)]
    [RequireComponent(typeof(PlatformerMotor2D))]
    public sealed class TimelineInputDriver : MonoBehaviour
    {
        TimelineMoveInput input;
        int step;
        PlatformerMotor2D motor;

        public TimelineMoveInput Input => input;

        public void Play(InputTimeline timeline)
        {
            input = new TimelineMoveInput(timeline);
            step = 0;
            if (motor == null) motor = GetComponent<PlatformerMotor2D>();
            motor.Input = input;
        }

        void FixedUpdate()
        {
            if (input == null) return;
            input.Tick(step * Time.fixedDeltaTime + 1e-4f);
            step++;
        }
    }
}
