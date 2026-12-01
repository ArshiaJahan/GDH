using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text;
using NUnit.Framework;
using Harness.Scenario;

namespace Harness.Save.Tests
{
    /// <summary>Round trip, golden fixtures, fuzz, interrupted write, newer version. One fixture so the SAVE summary line is emitted last.</summary>
    public class SaveSafetyTests
    {
        const int FuzzRuns = 200;
        const uint FuzzSeed = 20240229;

        string _dir;
        int _fixtures, _fuzz, _failures;

        [SetUp]
        public void SetUp()
        {
            _dir = Path.Combine(Path.GetTempPath(), "harness-save-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(_dir);
            SaveFile.FaultInjection = null;
        }

        [TearDown]
        public void TearDown()
        {
            SaveFile.FaultInjection = null;
            try { Directory.Delete(_dir, true); } catch (Exception) { }
        }

        [OneTimeTearDown]
        public void Summary() => ScenarioLog.Emit("SAVE", "fixtures", _fixtures, "fuzz", _fuzz, "failures", _failures);

        // ------------------------------------------------------------ helpers
        SaveFile Slot(string name = "slot1", int version = SampleMigrations.Current) => new SaveFile(name, version, SampleMigrations.Create(), null, _dir);

        static SampleSave Sample(int n) => new SampleSave
        {
            name = "Hero" + n, gold = 100 + n, level = 1 + n % 9, difficulty = 2,
            items = new List<SampleItem> { new SampleItem { id = "sword", count = 1 }, new SampleItem { id = "potion", count = n } }
        };

        void Check(string name, bool ok, string detail = "")
        {
            if (!ok) _failures++;
            ScenarioLog.Emit("SAVE", "check", name, "result", ok ? "pass" : "fail", "detail", detail);
            Assert.IsTrue(ok, name + " " + detail);
        }

        static string FixturePath(string file, [CallerFilePath] string here = "") => Path.Combine(Path.GetDirectoryName(here), "..", "Fixtures", file);

        // ------------------------------------------------------------ round trip
        [Test]
        public void RoundTrip_SaveThenLoad_IsStructurallyEqual()
        {
            var s = Slot(); var data = Sample(7);
            Check("roundtrip_write", s.Write(data).Ok);
            var r = s.Load<SampleSave>();
            Check("roundtrip_status", r.Status == SaveStatus.Ok, r.ToString());
            Check("roundtrip_equal", data.StructurallyEquals(r.Data));
            Check("roundtrip_utc", r.SavedAtUtc != null && r.SavedAtUtc.EndsWith("Z"), r.SavedAtUtc);
        }

        [Test]
        public void SecondWrite_KeepsPreviousAsBackup_AndMissingIsReported()
        {
            var s = Slot();
            Check("missing_first_launch", s.Load<SampleSave>().Status == SaveStatus.Missing);
            s.Write(Sample(1)); s.Write(Sample(2));
            Check("bak_exists", File.Exists(s.BackupPath));
            Check("main_is_latest", Sample(2).StructurallyEquals(s.Load<SampleSave>().Data));
            File.Delete(s.FilePath);
            var r = s.Load<SampleSave>();
            Check("main_missing_uses_bak", r.Status == SaveStatus.RecoveredFromBackup && Sample(1).StructurallyEquals(r.Data), r.ToString());
        }

        // ------------------------------------------------------------ golden fixtures
        [TestCase("v1.save.json", 1)]
        [TestCase("v2.save.json", 2)]
        public void GoldenFixture_MigratesToCurrent(string file, int fileVersion)
        {
            _fixtures++;
            var s = Slot("golden");
            File.Copy(FixturePath(file), s.FilePath);                 // copy: the fixture itself is never touched
            string before = File.ReadAllText(s.FilePath);
            var r = s.Load<SampleSave>();
            Check("golden_" + file + "_status", r.Status == SaveStatus.Ok, r.ToString());
            Check("golden_" + file + "_version", r.FileVersion == fileVersion);
            Check("golden_" + file + "_fields", r.Data != null && r.Data.name == "Ada" && r.Data.gold == 120 && r.Data.level == 3, r.Payload);
            if (fileVersion == 1)
            {
                Check("golden_v1_new_field_default", r.Data.difficulty == 1 && r.MigratedFrom == 1);
                Check("golden_v1_precopy", File.Exists(s.FilePath + ".pre-v1.bak"));
            }
            else Check("golden_v2_items", r.Data.items.Count == 2 && r.Data.items[1].count == 4 && r.Data.difficulty == 2);
            Check("golden_" + file + "_main_untouched_by_load", File.ReadAllText(s.FilePath) == before);
        }

        [Test]
        public void Migration_Missing_ReportsMigrationFailed_AndKeepsFile()
        {
            var s = new SaveFile("nomig", SampleMigrations.Current, new SaveMigrations(), null, _dir);
            File.Copy(FixturePath("v1.save.json"), s.FilePath);
            string before = File.ReadAllText(s.FilePath);
            var r = s.Load<SampleSave>();
            Check("migration_missing_status", r.Status == SaveStatus.MigrationFailed, r.ToString());
            Check("migration_missing_untouched", File.ReadAllText(s.FilePath) == before);
        }

        // ------------------------------------------------------------ fuzz
        [Test]
        public void Fuzz_CorruptMainFile_NeverThrows_RecoversOrReportsCorrupt()
        {
            var rng = new ScenarioRng(FuzzSeed);
            for (int i = 0; i < FuzzRuns; i++)
            {
                var s = Slot("fuzz");
                foreach (var f in Directory.GetFiles(_dir)) File.Delete(f);
                var good = Sample(i); var newer = Sample(i + 1000);
                s.Write(good); s.Write(newer);                    // main = newer, .bak = good
                bool hasBackup = i % 2 == 0;
                if (!hasBackup) File.Delete(s.BackupPath);

                byte[] bytes = File.ReadAllBytes(s.FilePath);
                string mode;
                switch (rng.Range(0, 4))
                {
                    case 0:
                        mode = "truncate";
                        Array.Resize(ref bytes, rng.Range(0, bytes.Length));      // 0..len-1 bytes kept
                        break;
                    case 1:
                        mode = "flip";
                        for (int k = rng.Range(1, 4); k > 0; k--) bytes[rng.Range(0, bytes.Length)] ^= (byte)rng.Range(1, 256);
                        break;
                    case 2:
                        mode = "empty"; bytes = new byte[0];
                        break;
                    default:
                        mode = "garbage"; bytes = new byte[rng.Range(1, 300)];
                        for (int k = 0; k < bytes.Length; k++) bytes[k] = (byte)rng.Range(0, 256);
                        break;
                }
                File.WriteAllBytes(s.FilePath, bytes);

                SaveLoadResult<SampleSave> r = null;
                Exception thrown = null;
                try { r = s.Load<SampleSave>(); } catch (Exception e) { thrown = e; }
                bool ok = thrown == null && (hasBackup
                    ? r.Status == SaveStatus.RecoveredFromBackup && good.StructurallyEquals(r.Data)
                    : r.Status == SaveStatus.Corrupt && r.Data == null);
                _fuzz++;
                if (!ok)
                {
                    _failures++;
                    ScenarioLog.Emit("SAVE", "check", "fuzz_" + i, "result", "fail", "mode", mode, "backup", hasBackup, "status", r == null ? "threw" : r.Status.ToString(), "err", thrown?.Message ?? "");
                }
                Assert.IsTrue(ok, $"fuzz run {i} mode={mode} backup={hasBackup} -> {(r == null ? thrown.ToString() : r.ToString())}");
            }
            ScenarioLog.Emit("SAVE", "check", "fuzz", "result", "pass", "runs", _fuzz, "seed", FuzzSeed);
        }

        [Test]
        public void Fuzz_BothFilesCorrupt_IsCorrupt_NotThrown()
        {
            var s = Slot("both");
            s.Write(Sample(1)); s.Write(Sample(2));
            File.WriteAllText(s.FilePath, "garbage"); File.WriteAllText(s.BackupPath, "{\"version\":1");
            var r = s.Load<SampleSave>();
            Check("both_corrupt", r.Status == SaveStatus.Corrupt && r.Data == null, r.ToString());
            Check("both_corrupt_files_kept", File.ReadAllText(s.FilePath) == "garbage");
        }

        [Test]
        public void CorruptMain_IsNotCopiedOverGoodBackup_OnNextWrite()
        {
            var s = Slot("keepbak");
            s.Write(Sample(1)); s.Write(Sample(2));                  // bak = 1
            File.WriteAllText(s.FilePath, "garbage");
            Check("write_after_corrupt", s.Write(Sample(3)).Ok);
            Check("main_is_3", Sample(3).StructurallyEquals(s.Load<SampleSave>().Data));
            File.Delete(s.FilePath);
            Check("bak_still_1", Sample(1).StructurallyEquals(s.Load<SampleSave>().Data));
        }

        // ------------------------------------------------------------ interrupted write
        [TestCase("after-temp-write")]
        [TestCase("before-replace")]
        public void InterruptedWrite_LeavesPreviousSaveIntact(string stage)
        {
            var s = Slot("crash");
            s.Write(Sample(1)); s.Write(Sample(2));
            SaveFile.FaultInjection = st => { if (st == stage) throw new IOException("simulated crash at " + st); };
            var w = s.Write(Sample(3));
            SaveFile.FaultInjection = null;
            Check("interrupted_write_reported", !w.Ok && w.Error.Contains("simulated crash"), w.Error);
            var r = s.Load<SampleSave>();
            Check("interrupted_previous_intact_" + stage, r.Status == SaveStatus.Ok && Sample(2).StructurallyEquals(r.Data), r.ToString());
            Check("interrupted_no_temp_left", !File.Exists(s.TempPath));
            Check("interrupted_next_write_ok", s.Write(Sample(4)).Ok && Sample(4).StructurallyEquals(s.Load<SampleSave>().Data));
        }

        // ------------------------------------------------------------ newer version
        [Test]
        public void NewerVersionFile_IsRefused_AndUntouched()
        {
            new SaveFile("future", 3, null, null, _dir).Write(Sample(9));   // a newer build wrote v3
            var s = Slot("future");
            byte[] before = File.ReadAllBytes(s.FilePath);
            var r = s.Load<SampleSave>();
            Check("future_refused", r.Status == SaveStatus.TooNew && r.Data == null && r.FileVersion == 3, r.ToString());
            var w = s.Write(Sample(1));
            Check("future_not_overwritten", !w.Ok);
            Check("future_bytes_identical", Convert.ToBase64String(File.ReadAllBytes(s.FilePath)) == Convert.ToBase64String(before));
            Check("future_no_bak_created", !File.Exists(s.BackupPath));
        }

        [Test]
        public void Crc32_MatchesKnownVector()
        {
            Check("crc32_vector", Crc32.Hex("123456789") == "cbf43926", Crc32.Hex("123456789"));
        }
    }
}
