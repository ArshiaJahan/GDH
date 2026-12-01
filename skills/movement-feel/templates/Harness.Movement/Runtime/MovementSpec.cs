using System.Globalization;
using UnityEngine;

namespace Harness.Movement
{
    /// <summary>
    /// Feel targets as designer-facing numbers (heights, times, speeds) plus the tolerances the scenario tests assert.
    /// The motor derives gravity and jump speed from these; nothing here is a magic constant.
    /// </summary>
    [CreateAssetMenu(menuName = "Harness/Movement Spec", fileName = "MovementSpec")]
    public class MovementSpec : ScriptableObject
    {
        [Header("Jump (units, seconds)")]
        [Min(0.01f)] public float jumpHeight = 3f;
        [Min(0.02f)] public float timeToApex = 0.4f;
        [Tooltip("Releasing jump while rising multiplies upward speed by this (0..1). 1 = no variable jump.")]
        [Range(0f, 1f)] public float releaseCut = 0.5f;
        [Tooltip("Gravity multiplier while falling (vy < 0).")]
        [Min(1f)] public float fallGravityMultiplier = 1.5f;
        [Min(0.1f)] public float terminalVelocity = 25f;

        [Header("Run")]
        [Min(0.01f)] public float maxSpeed = 8f;
        [Tooltip("Seconds from rest to max speed (linear ramp).")]
        [Min(0f)] public float accelTime = 0.2f;
        [Tooltip("Seconds from max speed to rest when input is released (linear ramp).")]
        [Min(0f)] public float decelTime = 0.1f;
        [Tooltip("Multiplier on accel/decel rates while airborne.")]
        [Min(0f)] public float airControl = 1f;

        [Header("Forgiveness (seconds)")]
        [Min(0f)] public float coyoteTime = 0.1f;
        [Min(0f)] public float jumpBuffer = 0.12f;

        [Header("Test tolerances (percent of target)")]
        public float apexTolerancePct = 5f;
        public float tApexTolerancePct = 8f;
        public float accelTolerancePct = 10f;
        public float stopTolerancePct = 10f;
        [Tooltip("Max spread of a metric across 30/60/144 fps runs.")]
        public float fpsSpreadPct = 2f;

        public float Gravity => 2f * jumpHeight / (timeToApex * timeToApex);
        public float JumpSpeed => 2f * jumpHeight / timeToApex;
        public float FallGravity => Gravity * fallGravityMultiplier;
        /// <summary>Height reached when jump is released at once: (cut*v0)^2 / 2g = cut^2 * H.</summary>
        public float MinJumpHeight => releaseCut * releaseCut * jumpHeight;
        /// <summary>Distance covered braking from max speed with a linear ramp: v*t/2.</summary>
        public float StopDistance => maxSpeed * decelTime * 0.5f;
        /// <summary>Time to reach 95% of max speed on a linear ramp.</summary>
        public float AccelT95 => 0.95f * accelTime;

        /// <summary>Spec JSON for scripts/analyze_arcs.py (targets + tolerances).</summary>
        public string ToSpecJson()
        {
            string F(float v) => v.ToString("0.######", CultureInfo.InvariantCulture);
            return "{\n"
                + "  \"apex_h\": {\"target\": " + F(jumpHeight) + ", \"tol_pct\": " + F(apexTolerancePct) + "},\n"
                + "  \"t_apex\": {\"target\": " + F(timeToApex) + ", \"tol_pct\": " + F(tApexTolerancePct) + "},\n"
                + "  \"accel_t95\": {\"target\": " + F(AccelT95) + ", \"tol_pct\": " + F(accelTolerancePct) + "},\n"
                + "  \"stop_dist\": {\"target\": " + F(StopDistance) + ", \"tol_pct\": " + F(stopTolerancePct) + "},\n"
                + "  \"max_spread_pct\": " + F(fpsSpreadPct) + "\n"
                + "}\n";
        }

        /// <summary>A throwaway instance with the defaults (for tests and quick starts).</summary>
        public static MovementSpec CreateDefault()
        {
            var s = CreateInstance<MovementSpec>();
            s.name = "MovementSpec(default)";
            return s;
        }
    }
}
