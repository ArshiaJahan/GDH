using System;
using System.Collections.Generic;
using UnityEngine;

namespace Harness.Save.Tests
{
    // Current shape (v2). Replace with your game's save DTO.
    [Serializable] public class SampleItem { public string id; public int count; }

    [Serializable]
    public class SampleSave
    {
        public string name;
        public int gold;
        public int level;
        public int difficulty;
        public List<SampleItem> items = new List<SampleItem>();

        public bool StructurallyEquals(SampleSave o)
        {
            if (o == null || name != o.name || gold != o.gold || level != o.level || difficulty != o.difficulty || items.Count != o.items.Count) return false;
            for (int i = 0; i < items.Count; i++) if (items[i].id != o.items[i].id || items[i].count != o.items[i].count) return false;
            return true;
        }
    }

    // Frozen v1 shape: never edit, it describes files already on players' disks.
    [Serializable] class SaveV1 { public string playerName; public int gold; public int level; }

    public static class SampleMigrations
    {
        public const int Current = 2;

        public static SaveMigrations Create() => new SaveMigrations().Register(1, V1ToV2);

        static string V1ToV2(string json)
        {
            var old = JsonUtility.FromJson<SaveV1>(json);
            return JsonUtility.ToJson(new SampleSave { name = old.playerName, gold = old.gold, level = old.level, difficulty = 1 });
        }
    }
}
