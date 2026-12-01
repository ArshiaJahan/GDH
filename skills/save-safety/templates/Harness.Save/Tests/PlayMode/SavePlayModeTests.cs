using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using Harness.Scenario;
using Harness.Scenario.Tests;

namespace Harness.Save.Tests
{
    /// <summary>The default location (Application.persistentDataPath) on the real player-side path, across frames.</summary>
    public class SavePlayModeTests : ScenarioFixture
    {
        [System.Serializable] class Tiny { public int a; public string b; }

        [UnityTest]
        public IEnumerator DefaultRoot_RoundTrip_AcrossFrames()
        {
            SaveFile.RootOverride = null;
            Assert.IsTrue(SaveFile.Root.StartsWith(Application.persistentDataPath));
            var s = new SaveFile("harness-playmode-" + Rng.NextUInt(), 1);
            try
            {
                Assert.IsTrue(s.Write(new Tiny { a = 5, b = "x" }).Ok);
                yield return null;
                var r = s.Load<Tiny>();
                bool ok = r.Status == SaveStatus.Ok && r.Data.a == 5 && r.Data.b == "x";
                ScenarioLog.Emit("SAVE", "check", "playmode_default_root_roundtrip", "result", ok ? "pass" : "fail");
                Assert.IsTrue(ok, r.ToString());
            }
            finally
            {
                foreach (var p in new[] { s.FilePath, s.BackupPath, s.TempPath }) if (File.Exists(p)) File.Delete(p);
            }
        }
    }
}
