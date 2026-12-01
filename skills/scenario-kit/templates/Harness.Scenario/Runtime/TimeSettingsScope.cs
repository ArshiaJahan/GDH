using System;
using UnityEngine;

namespace Harness.Scenario
{
    /// <summary>
    /// Simulates a frame rate deterministically. With captureFramerate set, Time.deltaTime is exactly 1/fps every frame
    /// whatever the real speed. Disposing restores every changed setting.
    /// </summary>
    public sealed class TimeSettingsScope : IDisposable
    {
        readonly int prevCapture;
        readonly float prevFixed;
        readonly float prevScale;
        readonly int prevVSync;
        readonly int prevTarget;
        bool disposed;

        /// <param name="captureFramerate">0 = leave Time.captureFramerate unchanged.</param>
        /// <param name="fixedDeltaTime">0 = leave Time.fixedDeltaTime unchanged.</param>
        public TimeSettingsScope(int captureFramerate = 0, float fixedDeltaTime = 0f, float timeScale = 1f)
        {
            prevCapture = Time.captureFramerate;
            prevFixed = Time.fixedDeltaTime;
            prevScale = Time.timeScale;
            prevVSync = QualitySettings.vSyncCount;
            prevTarget = Application.targetFrameRate;

            if (captureFramerate > 0) Time.captureFramerate = captureFramerate;
            if (fixedDeltaTime > 0f) Time.fixedDeltaTime = fixedDeltaTime;
            Time.timeScale = timeScale;
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = -1;
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            Time.captureFramerate = prevCapture;
            Time.fixedDeltaTime = prevFixed;
            Time.timeScale = prevScale;
            QualitySettings.vSyncCount = prevVSync;
            Application.targetFrameRate = prevTarget;
        }
    }
}
