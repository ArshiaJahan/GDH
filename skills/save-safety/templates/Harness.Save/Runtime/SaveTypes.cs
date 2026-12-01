using System;
using UnityEngine;

namespace Harness.Save
{
    public enum SaveStatus
    {
        Ok,                  // main file verified (and migrated when it was older)
        RecoveredFromBackup, // main file missing/corrupt, <name>.bak verified and used
        Corrupt,             // nothing readable; files left as they are
        Missing,             // no save and no backup: first launch
        TooNew,              // file written by a newer build: refused, file untouched
        MigrationFailed      // file is intact but a migration step is missing or threw: file untouched
    }

    /// <summary>The on-disk wrapper. JsonUtility needs public fields. checksum = CRC32 (8 hex) of version, savedAtUtc and payload.</summary>
    [Serializable]
    public class SaveEnvelope
    {
        public int version;
        public string checksum;
        public string savedAtUtc;
        public string payload;
    }

    /// <summary>Pluggable payload serializer. Default JsonUtility; swap in Newtonsoft behind this seam.</summary>
    public interface ISaveSerializer
    {
        string Serialize(object data);
        T Deserialize<T>(string json);
    }

    public sealed class JsonUtilitySerializer : ISaveSerializer
    {
        public string Serialize(object data) => JsonUtility.ToJson(data);
        public T Deserialize<T>(string json) => JsonUtility.FromJson<T>(json);
    }

    public class SaveLoadResult
    {
        public SaveStatus Status;
        public string Payload;        // payload JSON at the current version (null unless Ok/RecoveredFromBackup)
        public int FileVersion;       // version found on disk (0 when unreadable)
        public int MigratedFrom;      // == FileVersion when migrations ran, else 0
        public string SavedAtUtc;
        public string Error;          // human-readable reason when not Ok
        public bool IsUsable => Status == SaveStatus.Ok || Status == SaveStatus.RecoveredFromBackup;
        public override string ToString() => $"{Status} v{FileVersion}{(string.IsNullOrEmpty(Error) ? "" : " (" + Error + ")")}";
    }

    public sealed class SaveLoadResult<T> : SaveLoadResult
    {
        public T Data;                // default(T) unless usable
    }

    public sealed class SaveWriteResult
    {
        public bool Ok;
        public string Error;
        public string Path;
    }
}
