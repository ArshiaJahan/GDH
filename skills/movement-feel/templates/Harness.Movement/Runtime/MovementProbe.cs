using System;
using System.Collections;
using System.Collections.Generic;
using Harness.Scenario;
using UnityEngine;

namespace Harness.Movement
{
    /// <summary>
    /// Records a movement trace (t,x,y,vx,vy,grounded) to a CSV and logs one [MOVE] summary line. Drop it on ANY
    /// controller: it uses IMotionSource if the object has one, else CharacterController, Rigidbody2D or Rigidbody,
    /// else differentiates the position. Override with VelocityFunc / GroundedFunc for custom controllers.
    /// Default sampling is once per physics step (arcs then do not depend on the render rate); Frame mode samples in
    /// LateUpdate for controllers that move in Update.
    /// </summary>
    public class MovementProbe : MonoBehaviour
    {
        public enum SampleMode { FixedStep, Frame }
        public enum PlaneMode { XY, XZ }

        public SampleMode mode = SampleMode.FixedStep;
        [Tooltip("XY for 2D side view. XZ for top-down 3D (z is written to the y column).")]
        public PlaneMode plane = PlaneMode.XY;
        [Tooltip("Frame mode only: below this vertical speed a CharacterController/Rigidbody with no ground info counts as grounded.")]
        public float groundedVerticalSpeed = 0.01f;

        public Func<Vector2> VelocityFunc;
        public Func<bool> GroundedFunc;

        readonly List<MovementMetrics.Sample> samples = new List<MovementMetrics.Sample>();
        TraceWriter trace;
        string scenario;
        bool running;
        int steps;
        float frameStartTime;
        int frameStart;
        Vector2 prevPos; float prevT; bool hasPrev;

        IMotionSource source; CharacterController cc; Rigidbody2D rb2; Rigidbody rb3;
        Collider2D col2; Collider col3;

        public string TracePath => trace != null ? trace.Path : null;
        public IReadOnlyList<MovementMetrics.Sample> Samples => samples;

        /// <summary>Start recording (opens RunDir/&lt;scenario&gt;.csv). Call right before the scenario's first input.</summary>
        public MovementProbe Begin(string scenarioName)
        {
            Finish();
            scenario = scenarioName;
            source = GetComponent<IMotionSource>();
            cc = GetComponent<CharacterController>();
            rb2 = GetComponent<Rigidbody2D>();
            rb3 = GetComponent<Rigidbody>();
            col2 = GetComponent<Collider2D>();
            col3 = GetComponent<Collider>();
            samples.Clear();
            trace = new TraceWriter(scenarioName, "t", "x", "y", "vx", "vy", "grounded");
            steps = 0; hasPrev = false;
            frameStartTime = Time.time; frameStart = Time.frameCount;
            running = true;
            Record(0f);
            if (mode == SampleMode.FixedStep) StartCoroutine(FixedLoop());
            return this;
        }

        IEnumerator FixedLoop()
        {
            var wait = new WaitForFixedUpdate();
            while (running)
            {
                yield return wait;                       // after the physics step: state is consistent
                if (!running) yield break;
                steps++;
                Record(steps * Time.fixedDeltaTime);
            }
        }

        void LateUpdate()
        {
            if (running && mode == SampleMode.Frame) Record(Time.time - frameStartTime);
        }

        void Record(float t)
        {
            Vector2 pos = Position();
            Vector2 vel = Velocity(pos, t);
            bool g = Grounded(vel);
            samples.Add(new MovementMetrics.Sample(t, pos.x, pos.y, vel.x, vel.y, g));
            trace.Row(t, pos.x, pos.y, vel.x, vel.y, g ? 1 : 0);
        }

        Vector2 Position()
        {
            Vector3 p = rb2 != null ? (Vector3)rb2.position : transform.position;
            return plane == PlaneMode.XY ? new Vector2(p.x, p.y) : new Vector2(p.x, p.z);
        }

        Vector2 Velocity(Vector2 pos, float t)
        {
            Vector2 v;
            if (VelocityFunc != null) v = VelocityFunc();
            else if (source != null) v = source.Velocity;
            else if (cc != null) v = Plane(cc.velocity);
            else if (rb2 != null) v = rb2.linearVelocity;
            else if (rb3 != null) v = Plane(rb3.linearVelocity);
            else v = hasPrev && t > prevT ? (pos - prevPos) / (t - prevT) : Vector2.zero;
            prevPos = pos; prevT = t; hasPrev = true;
            return v;
        }

        Vector2 Plane(Vector3 v) => plane == PlaneMode.XY ? new Vector2(v.x, v.y) : new Vector2(v.x, v.z);

        bool Grounded(Vector2 vel)
        {
            if (GroundedFunc != null) return GroundedFunc();
            if (source != null) return source.Grounded;
            if (cc != null) return cc.isGrounded;
            if (col2 != null) return vel.y <= groundedVerticalSpeed && TouchingBelow2D(col2.bounds);
            if (col3 != null)
            {
                Bounds b = col3.bounds;
                return vel.y <= groundedVerticalSpeed && Physics.Raycast(b.center, Vector3.down, b.extents.y + 0.06f);
            }
            return Mathf.Abs(vel.y) < groundedVerticalSpeed;
        }

        bool TouchingBelow2D(Bounds b)
        {
            var hits = Physics2D.BoxCastAll(b.center, b.size, 0f, Vector2.down, 0.06f, ~0);
            foreach (var h in hits) if (h.collider != col2 && !h.collider.isTrigger) return true;
            return false;
        }

        /// <summary>Stop, close the CSV, compute metrics and emit [MOVE]. Safe to call twice.</summary>
        public MovementMetrics.Result Finish()
        {
            if (!running) return default;
            running = false;
            trace.Dispose();
            var r = MovementMetrics.Compute(samples);
            float dur = Time.time - frameStartTime;
            float fps = dur > 1e-4f ? (Time.frameCount - frameStart) / dur : 0f;
            var kv = new List<object> { "scenario", scenario };
            void Add(string k, float v) { if (!float.IsNaN(v)) { kv.Add(k); kv.Add(v); } }
            Add("apex_h", r.ApexH); Add("t_apex", r.TApex); Add("hang", r.Hang);
            Add("accel_t95", r.AccelT95); Add("stop_dist", r.StopDist);
            kv.Add("fps"); kv.Add(Mathf.Round(fps * 100f) / 100f);
            ScenarioLog.Emit("MOVE", kv.ToArray());
            return r;
        }

        void OnDestroy() { if (running) { running = false; trace?.Dispose(); } }
    }
}
