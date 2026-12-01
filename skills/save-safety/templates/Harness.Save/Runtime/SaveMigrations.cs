using System;
using System.Collections.Generic;

namespace Harness.Save
{
    /// <summary>
    /// Chain of payload upgrades: step N turns payload JSON of version N into payload JSON of version N+1.
    /// Steps are pure string -> string functions; parse with a frozen intermediate type per old version
    /// (JsonUtility.FromJson&lt;SaveV1&gt;), build the next shape, return JsonUtility.ToJson. Never edit a released step.
    /// </summary>
    public sealed class SaveMigrations
    {
        readonly Dictionary<int, Func<string, string>> _steps = new Dictionary<int, Func<string, string>>();

        public SaveMigrations Register(int fromVersion, Func<string, string> step)
        {
            if (step == null) throw new ArgumentNullException(nameof(step));
            if (_steps.ContainsKey(fromVersion)) throw new InvalidOperationException($"migration from v{fromVersion} already registered");
            _steps[fromVersion] = step;
            return this;
        }

        public bool Has(int fromVersion) => _steps.ContainsKey(fromVersion);

        /// <summary>Upgrade step by step. Returns false (payload untouched) when a step is missing or throws.</summary>
        public bool TryUpgrade(string payload, int from, int to, out string upgraded, out string error)
        {
            upgraded = payload; error = null;
            string cur = payload;
            for (int v = from; v < to; v++)
            {
                if (!_steps.TryGetValue(v, out var step)) { error = $"no migration registered from v{v} to v{v + 1}"; return false; }
                try
                {
                    cur = step(cur);
                    if (string.IsNullOrEmpty(cur)) { error = $"migration v{v}->v{v + 1} returned empty"; return false; }
                }
                catch (Exception e) { error = $"migration v{v}->v{v + 1} threw {e.GetType().Name}: {e.Message}"; return false; }
            }
            upgraded = cur;
            return true;
        }
    }
}
