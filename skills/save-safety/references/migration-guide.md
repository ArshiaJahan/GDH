# Adding save version N+1

Order matters. The golden fixture of the old version is created BEFORE any DTO change, so the test fails if the migration is wrong.

1. **Snapshot the current version.** Run the game (or a test) at the current version N and write a real save with `SaveFile.Write`.
   Copy that file to `Tests/Fixtures/vN.save.json` (e.g. `v2.save.json`). Use a save with every field filled in, lists with 2+ items.
   Fixtures are envelopes (`version`, `checksum`, `savedAtUtc`, `payload`), so they exercise the checksum path too.
2. **Add the fixture test first.** Add `[TestCase("vN.save.json", N)]` to the golden test: it loads the file and checks field values.
   It must pass on the current code. Commit this alone.
3. **Freeze the old shape.** Copy the current DTO to `SaveVN` (private, `[Serializable]`, never edited again). Do not reference
   live types from it (no enums or nested classes you will change); copy those too, or store them as int/string.
4. **Change the DTO** to the new shape and set `CurrentVersion = N+1` where the `SaveFile` is created.
5. **Register the step**: `migrations.Register(N, json => { var old = JsonUtility.FromJson<SaveVN>(json); return JsonUtility.ToJson(new Save{...}); })`.
   Pure function: no I/O, no `Time`, no random, no scene access. Give every new field an explicit default.
6. **Write the migration test**: load `vN.save.json` and assert the new fields hold the defaults you chose and old values survive.
   Add a chain test (vN-1 -> N+1) when more than one step exists: the chain runs step by step, never skips.
7. Run the Save tests. `SAVE fixtures=<n> fuzz=200 failures=0` must print; `n` equals the number of released versions.

## Rules
- Never edit a fixture of a released version. If it fails, the migration or the DTO is wrong.
- Never edit or reorder a registered step that has shipped. A bug in it is fixed by a new step N+1 -> N+2 that repairs the data.
- Do not delete a version's step ever: a player can skip updates and arrive from v1.
- A migration never writes files. `SaveFile.Load` migrates in memory; the next `Write` stores the new version and keeps the old file as `.bak`.
  `SaveFile` also copies the pre-migration file once to `<name>.save.pre-vN.bak`. Keep that copy until the version is stable.
- Version numbers are integers that only go up. Downgrades are not supported: a file newer than the build returns `TooNew`
  and is left alone. Tell the player to update the game; do not offer "start new game" without a backup warning.
- Removing a field: drop it from the DTO; JsonUtility ignores unknown JSON. Renaming a field: needs a step (JsonUtility cannot alias names).
- Changing the meaning of a value (units, enum order) needs a step even when the shape is unchanged.
- Released game? Changing the save format is the user's decision: ask before step 4.

## Adopting a game that has no version yet
Treat the existing format as v1. Wrap it: the old file has no envelope, so write a one-time importer that reads the raw legacy file,
saves it through `SaveFile.WriteRaw` as v1 (payload = the legacy JSON string), and renames the legacy file to `<name>.legacy`
(never deletes it). Then proceed from step 1 with that file as `v1.save.json`.
