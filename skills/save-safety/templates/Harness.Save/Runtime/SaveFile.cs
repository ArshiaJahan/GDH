using System;
using System.IO;
using System.Text;
using UnityEngine;
using Harness.Scenario;

namespace Harness.Save
{
    /// <summary>
    /// One save slot = one file `&lt;root&gt;/&lt;name&gt;.save` plus `&lt;name&gt;.save.bak`.
    /// Write: envelope -> temp file in the same folder -> flush to disk -> File.Replace (old main becomes .bak) or Move.
    /// Load: verify checksum -> else try .bak -> else typed result. Load never throws; Write never throws.
    /// A file with a version newer than CurrentVersion is refused (TooNew) and is never overwritten.
    /// </summary>
    public sealed class SaveFile
    {
        static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);

        /// <summary>Tests point this at a temp folder. Null = Application.persistentDataPath/saves.</summary>
        public static string RootOverride;
        /// <summary>Test hook: called with a stage name ("after-temp-write", "before-replace"); throw to simulate a crash.</summary>
        public static Action<string> FaultInjection;
        /// <summary>Emit [SAVE] event lines through ScenarioLog (off by default so shipped games do no extra IO).</summary>
        public static bool LogEvents;

        public static string Root => RootOverride ?? System.IO.Path.Combine(Application.persistentDataPath, "saves");

        public string FilePath { get; }
        public string BackupPath => FilePath + ".bak";
        public string TempPath => FilePath + ".tmp";
        public int CurrentVersion { get; }
        public SaveMigrations Migrations { get; }
        public ISaveSerializer Serializer { get; }
        /// <summary>Before the first load that migrates, copy the old file to &lt;name&gt;.save.pre-v&lt;N&gt;.bak (once).</summary>
        public bool KeepPreMigrationCopy = true;

        public SaveFile(string name, int currentVersion, SaveMigrations migrations = null, ISaveSerializer serializer = null, string root = null)
        {
            if (string.IsNullOrEmpty(name)) throw new ArgumentException("name");
            if (currentVersion < 1) throw new ArgumentOutOfRangeException(nameof(currentVersion));
            FilePath = System.IO.Path.Combine(root ?? Root, name + ".save");
            CurrentVersion = currentVersion;
            Migrations = migrations ?? new SaveMigrations();
            Serializer = serializer ?? new JsonUtilitySerializer();
        }

        // ---------------------------------------------------------------- write

        public SaveWriteResult Write<T>(T data) => WriteRaw(Serializer.Serialize(data));

        public SaveWriteResult WriteRaw(string payload)
        {
            var res = new SaveWriteResult { Path = FilePath };
            try
            {
                if (payload == null) throw new ArgumentNullException(nameof(payload));
                // Never overwrite a file written by a newer build.
                var existing = Inspect(FilePath);
                if (existing.state == FileState.Valid && existing.env.version > CurrentVersion)
                    return Fail(res, $"existing save is v{existing.env.version}, this build writes v{CurrentVersion}");

                var env = new SaveEnvelope { version = CurrentVersion, savedAtUtc = DateTime.UtcNow.ToString("o"), payload = payload };
                env.checksum = ChecksumOf(env);
                byte[] bytes = Utf8.GetBytes(JsonUtility.ToJson(env));

                string dir = System.IO.Path.GetDirectoryName(FilePath);
                Directory.CreateDirectory(dir);
                try
                {
                    using (var fs = new FileStream(TempPath, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        fs.Write(bytes, 0, bytes.Length);
                        fs.Flush(true); // fsync: the data is on disk before the rename
                    }
                    FaultInjection?.Invoke("after-temp-write");
                    // Only a verified main file may become the backup; a corrupt one must not replace a good .bak.
                    bool keepAsBackup = existing.state == FileState.Valid;
                    FaultInjection?.Invoke("before-replace");
                    if (!File.Exists(FilePath)) File.Move(TempPath, FilePath);
                    else if (keepAsBackup) ReplaceWithBackup();
                    else File.Replace(TempPath, FilePath, null, true);
                }
                catch
                {
                    TryDelete(TempPath); // the previous main/.bak are untouched
                    throw;
                }
                res.Ok = true;
                if (LogEvents) ScenarioLog.Emit("SAVE", "event", "write", "path", System.IO.Path.GetFileName(FilePath), "version", CurrentVersion, "bytes", bytes.Length);
                return res;
            }
            catch (Exception e)
            {
                return Fail(res, e.GetType().Name + ": " + e.Message);
            }
        }

        void ReplaceWithBackup()
        {
            try { File.Replace(TempPath, FilePath, BackupPath, true); }
            catch (PlatformNotSupportedException)
            {
                File.Copy(FilePath, BackupPath, true);
                File.Delete(FilePath);
                File.Move(TempPath, FilePath);
            }
        }

        SaveWriteResult Fail(SaveWriteResult r, string error)
        {
            r.Ok = false; r.Error = error;
            if (LogEvents) ScenarioLog.Emit("SAVE", "event", "write-failed", "error", error);
            return r;
        }

        // ---------------------------------------------------------------- load

        public SaveLoadResult<T> Load<T>()
        {
            var raw = LoadRaw();
            var r = new SaveLoadResult<T>
            {
                Status = raw.Status, Payload = raw.Payload, FileVersion = raw.FileVersion, MigratedFrom = raw.MigratedFrom,
                SavedAtUtc = raw.SavedAtUtc, Error = raw.Error
            };
            if (raw.IsUsable)
            {
                try { r.Data = Serializer.Deserialize<T>(raw.Payload); }
                catch (Exception e)
                {
                    r.Status = SaveStatus.Corrupt; r.Payload = null; r.Error = "payload does not deserialize: " + e.Message;
                }
            }
            return r;
        }

        public SaveLoadResult LoadRaw()
        {
            SaveLoadResult result;
            try { result = LoadCore(); }
            catch (Exception e) { result = new SaveLoadResult { Status = SaveStatus.Corrupt, Error = "unexpected " + e.GetType().Name + ": " + e.Message }; }
            if (LogEvents) ScenarioLog.Emit("SAVE", "event", "load", "status", result.Status.ToString(), "version", result.FileVersion, "error", result.Error ?? "");
            return result;
        }

        SaveLoadResult LoadCore()
        {
            var main = Inspect(FilePath);
            if (main.state == FileState.Valid)
            {
                var r = Finish(main.env, FilePath, false);
                // A main file that is valid but fails to migrate is not a reason to fall back silently; report it.
                return r;
            }
            var bak = Inspect(BackupPath);
            if (main.state == FileState.Absent && bak.state == FileState.Absent) return new SaveLoadResult { Status = SaveStatus.Missing, Error = "no save" };
            if (bak.state == FileState.Valid)
            {
                var r = Finish(bak.env, BackupPath, true);
                if (r.Status == SaveStatus.Ok) r.Status = SaveStatus.RecoveredFromBackup;
                if (r.IsUsable) r.Error = "main file " + main.state.ToString().ToLowerInvariant() + ", used .bak";
                return r;
            }
            return new SaveLoadResult { Status = SaveStatus.Corrupt, Error = $"main {main.state}, backup {bak.state}" };
        }

        SaveLoadResult Finish(SaveEnvelope env, string fromPath, bool isBackup)
        {
            var r = new SaveLoadResult { FileVersion = env.version, SavedAtUtc = env.savedAtUtc };
            if (env.version > CurrentVersion)
            {
                r.Status = SaveStatus.TooNew; r.Error = $"file is v{env.version}, this build reads up to v{CurrentVersion}; file left untouched";
                return r;
            }
            string payload = env.payload;
            if (env.version < CurrentVersion)
            {
                if (KeepPreMigrationCopy) TryCopyOnce(fromPath, FilePath + ".pre-v" + env.version + ".bak");
                if (!Migrations.TryUpgrade(payload, env.version, CurrentVersion, out payload, out string err))
                {
                    r.Status = SaveStatus.MigrationFailed; r.Error = err;
                    return r;
                }
                r.MigratedFrom = env.version;
            }
            r.Status = SaveStatus.Ok; r.Payload = payload;
            return r;
        }

        // ---------------------------------------------------------------- verification helpers

        enum FileState { Absent, Unreadable, Empty, NotJson, BadChecksum, Valid }

        static (FileState state, SaveEnvelope env) Inspect(string path)
        {
            try
            {
                if (!File.Exists(path)) return (FileState.Absent, null);
                string text = Utf8.GetString(File.ReadAllBytes(path));
                string trimmed = text.Trim();
                if (trimmed.Length == 0) return (FileState.Empty, null);
                if (trimmed[0] != '{' || trimmed[trimmed.Length - 1] != '}') return (FileState.NotJson, null);
                SaveEnvelope env;
                try { env = JsonUtility.FromJson<SaveEnvelope>(trimmed); }
                catch (Exception) { return (FileState.NotJson, null); }
                if (env == null || env.payload == null || string.IsNullOrEmpty(env.checksum) || env.version < 1) return (FileState.NotJson, null);
                if (!string.Equals(env.checksum, ChecksumOf(env), StringComparison.Ordinal)) return (FileState.BadChecksum, null);
                return (FileState.Valid, env);
            }
            catch (Exception) { return (FileState.Unreadable, null); }
        }

        public static string ChecksumOf(SaveEnvelope e) => Crc32.Hex(e.version + "\n" + e.savedAtUtc + "\n" + e.payload);

        static void TryDelete(string p) { try { if (File.Exists(p)) File.Delete(p); } catch (Exception) { } }
        static void TryCopyOnce(string from, string to) { try { if (!File.Exists(to)) File.Copy(from, to, false); } catch (Exception) { } }
    }
}
