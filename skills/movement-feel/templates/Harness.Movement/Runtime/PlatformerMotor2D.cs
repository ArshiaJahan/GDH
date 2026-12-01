using System;
using UnityEngine;

namespace Harness.Movement
{
    /// <summary>
    /// Reference 2D platformer motor. All simulation runs in FixedUpdate on a Rigidbody2D (gravity scale 0; the motor
    /// applies its own gravity), so arcs depend on Time.fixedDeltaTime and not on the render frame rate. Position is
    /// advanced with the average of start and end velocity of the step, which makes constant-acceleration arcs
    /// (gravity, linear run ramps) exact at any fixed step instead of ~dt/T too low.
    /// Gravity and jump speed come from MovementSpec: g = 2H/T^2, v0 = 2H/T.
    /// Rigidbody2D interpolation is on, so rendering stays smooth at any frame rate.
    /// </summary>
    [DefaultExecutionOrder(100)]
    [RequireComponent(typeof(Rigidbody2D))]
    public class PlatformerMotor2D : MonoBehaviour, IMotionSource
    {
        public MovementSpec spec;
        public LayerMask groundMask = ~0;
        [Tooltip("How far below the collider counts as ground.")]
        public float groundCheckDistance = 0.06f;
        [Tooltip("Surfaces whose normal.y is below this are walls/ceilings, not ground.")]
        [Range(0f, 1f)] public float minGroundNormalY = 0.7f;

        const float Eps = 1e-4f;
        static PhysicsMaterial2D slippery;

        Rigidbody2D rb;
        readonly RaycastHit2D[] hits = new RaycastHit2D[8];
        ContactFilter2D filter;
        Vector2 vel;            // logical velocity at the end of the last step
        Vector2 lastSet;        // what we handed to the Rigidbody2D
        bool hasStepped;
        bool grounded;
        float timeSinceGrounded = 999f;
        float bufferTimer = -1f;
        bool jumpedThisAir;
        bool cutDone;

        public IMoveInput Input { get; set; }
        public Vector2 Velocity => vel;
        public bool Grounded => grounded;
        public float TimeSinceGrounded => timeSinceGrounded;
        public int JumpCount { get; private set; }
        public float Gravity => spec.Gravity;
        public float FallGravity => spec.FallGravity;
        /// <summary>Fired in FixedUpdate right after a jump starts (argument: jump speed).</summary>
        public event Action<float> Jumped;

        void Awake()
        {
            rb = GetComponent<Rigidbody2D>();
            if (spec == null) spec = MovementSpec.CreateDefault();
            rb.gravityScale = 0f;
            rb.freezeRotation = true;
            rb.linearDamping = 0f;
            rb.interpolation = RigidbodyInterpolation2D.Interpolate;
            rb.collisionDetectionMode = CollisionDetectionMode2D.Continuous;
            foreach (var c in GetComponents<Collider2D>())
                if (c.sharedMaterial == null) c.sharedMaterial = slippery ??= new PhysicsMaterial2D("HarnessMotorSlippery") { friction = 0f, bounciness = 0f }; // friction would eat the velocity we set
            filter = new ContactFilter2D { useLayerMask = true, layerMask = groundMask, useTriggers = false };
        }

        void FixedUpdate() => Step(Time.fixedDeltaTime);

        /// <summary>One physics step. Public so a headless test can also single-step it.</summary>
        public void Step(float dt)
        {
            if (hasStepped) AdoptPhysicsResult();

            // Ground check: all of the collider, straight down. Rising means not grounded (leaving the floor).
            filter.layerMask = groundMask;
            bool touching = false;
            int n = rb.Cast(Vector2.down, filter, hits, groundCheckDistance);
            for (int i = 0; i < n; i++)
                if (hits[i].normal.y >= minGroundNormalY) { touching = true; break; }
            grounded = touching && vel.y <= 0.01f;
            if (grounded) { timeSinceGrounded = 0f; jumpedThisAir = false; cutDone = false; }
            else timeSinceGrounded += dt;

            // Input
            float h = 0f; bool held = false;
            if (Input != null)
            {
                h = Mathf.Clamp(Input.Horizontal, -1f, 1f);
                held = Input.JumpHeld;
                if (Input.ConsumeJumpPressed()) bufferTimer = spec.jumpBuffer;
            }

            // Jump: buffered press + (grounded or inside coyote time), once per airtime.
            bool canJump = !jumpedThisAir && (grounded || timeSinceGrounded <= spec.coyoteTime + Eps);
            if (bufferTimer >= -Eps && canJump)
            {
                vel.y = spec.JumpSpeed;
                jumpedThisAir = true; cutDone = false; grounded = false;
                bufferTimer = -1f;
                JumpCount++;
                Jumped?.Invoke(vel.y);
            }
            bufferTimer -= dt;

            // Variable jump: releasing while rising cuts upward speed once.
            if (jumpedThisAir && !cutDone && !held && vel.y > 0f)
            {
                vel.y *= spec.releaseCut;
                cutDone = true;
            }

            Vector2 v0 = vel;   // velocity at the start of this step (after jump/cut)

            // Horizontal: linear ramps toward input * maxSpeed.
            float target = h * spec.maxSpeed;
            bool accelerating = Mathf.Abs(h) > 0.01f && (vel.x == 0f || Mathf.Sign(vel.x) == Mathf.Sign(h));
            float time = accelerating ? spec.accelTime : spec.decelTime;
            float air = grounded ? 1f : spec.airControl;
            float rate = time <= 0f ? float.PositiveInfinity : spec.maxSpeed / time * air;
            vel.x = float.IsInfinity(rate) ? target : Mathf.MoveTowards(vel.x, target, rate * dt);

            // Vertical: gravity (heavier when falling), clamped fall speed; resting on ground means no gravity.
            if (grounded && vel.y <= 0f) vel.y = 0f;
            else
            {
                float g = vel.y < 0f ? spec.FallGravity : spec.Gravity;
                vel.y = Mathf.Max(vel.y - g * dt, -spec.terminalVelocity);
            }

            lastSet = (v0 + vel) * 0.5f;
            rb.linearVelocity = lastSet;
            hasStepped = true;
        }

        // Box2D already resolved contacts; if it removed most of the velocity we asked for, we hit a wall/ceiling.
        void AdoptPhysicsResult()
        {
            Vector2 got = rb.linearVelocity;
            if (Mathf.Abs(lastSet.x) > 0.05f && got.x * Mathf.Sign(lastSet.x) < Mathf.Abs(lastSet.x) * 0.5f) vel.x = 0f;
            if (lastSet.y > 0.05f && got.y < lastSet.y * 0.5f && vel.y > 0f) vel.y = 0f;
        }

        /// <summary>Teleport and clear all motion state (tests, respawn).</summary>
        public void ResetState(Vector2 position)
        {
            vel = lastSet = Vector2.zero;
            hasStepped = false; grounded = false;
            timeSinceGrounded = 999f; bufferTimer = -1f; jumpedThisAir = false; cutDone = false;
            rb.position = position;
            rb.linearVelocity = Vector2.zero;
        }
    }
}
