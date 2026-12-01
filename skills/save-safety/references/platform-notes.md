# Platform notes for saves

Verified items say so; everything else is `[UNVERIFIED]` (not run on that platform in this repo).

## Desktop (Windows, macOS, Linux)
- `Application.persistentDataPath` is per user and writable. Harness.Save atomic write, backup and recovery: verified only by the Unity 6000.3.21f1 EditMode and PlayMode test run on macOS on 2026-11-30 (26 EditMode + PlayMode tests passed, 200-case corruption fuzz, 0 failures). Not verified in a player build or on any other OS. [UNVERIFIED]
- Antivirus or sync clients can briefly lock a file: `File.Replace` may throw `IOException`. `SaveFile.Write` returns `Ok=false` with the error and leaves the previous save intact; retry on the next autosave. [UNVERIFIED on Windows]
- Cross-volume: the temp file lives next to the target (same folder) on purpose, so the replace is a rename and not a copy.

## WebGL
- `persistentDataPath` is backed by IndexedDB through Emscripten's virtual FS (`/idbfs/<hash>`). Writes are NOT durable until the FS is synced to IndexedDB (`FS.syncfs(false, cb)`), which Unity triggers on its own at intervals but not on tab close.
  Call a JS plugin that runs `FS.syncfs(false, ...)` after every successful `SaveFile.Write` (and on `visibilitychange` hidden). [UNVERIFIED: no WebGL build made here]
- `File.Replace` support in the WebGL runtime is uncertain; `SaveFile` falls back to copy + delete + move when `PlatformNotSupportedException` is thrown. Other exception types are reported as a failed write. [UNVERIFIED]
- Fallback when the FS is unavailable (private browsing, quota): `PlayerPrefs` holding the envelope string (it is the same IndexedDB-backed store). Keep it small (a few hundred KB at most; browsers cap per-origin storage) and call `PlayerPrefs.Save()`.
  Detect failure from `SaveWriteResult.Ok == false` and switch the slot to a `PlayerPrefs`-backed store behind your own interface.
- No threads and no blocking I/O assumptions: keep saves small and synchronous.

## Mobile (iOS, Android)
- The OS can kill the app at any moment, usually while backgrounding: save on `OnApplicationPause(true)`, not only on quit (`OnApplicationQuit` often never runs). Atomic write is what protects a kill mid-save. [UNVERIFIED on device]
- iOS: `persistentDataPath` is included in iCloud/iTunes backups unless excluded; `UnityEngine.iOS.Device.SetNoBackupFlag(path)` for caches, not for saves. Restored backups can bring back an OLDER file: this is why versioning and `TooNew`/older handling matter. [UNVERIFIED]
- Android: app data may be wiped by "clear storage" and is restored by Auto Backup (up to 25 MB, subject to `allowBackup`) possibly onto a different device model. [UNVERIFIED]
- Low disk space: `Write` fails with `IOException`; surface it to the player, never ignore it.

## Consoles
- Console platforms ship their own save-data APIs (mount, commit, quota, per-user containers, required "saving, do not turn off" indicators). Plain `System.IO` is usually not allowed for saves. Put the console API behind a small interface that stores/loads the envelope string; the envelope, checksum, migrations and tests stay the same. [UNVERIFIED: platform SDK documentation is under NDA and was not read]
- Platform holders typically require save corruption handling and a defined behaviour when storage is full. [UNVERIFIED]

## Steam Cloud and other cloud sync
- Steam Auto-Cloud syncs files under the configured root. Conflicts happen when two machines changed the same file offline; Steam asks the player which one to keep, or newest wins depending on settings. [UNVERIFIED]
- Do not sync `.tmp`; do sync the main file. Syncing `.bak` is optional. Exclude `*.tmp` in the Auto-Cloud file patterns. [UNVERIFIED]
- Compare `savedAtUtc` plus a play-time or save-counter field when you resolve conflicts yourself; wall clocks can be wrong, so never delete the loser, keep it as `<name>.conflict`. [UNVERIFIED]
- A cloud-restored file from a newer game version arrives as `TooNew`: show "update the game", do not overwrite.

## All platforms
- Use UTC for stored timestamps (`DateTime.UtcNow`, ISO 8601). Local time breaks on time-zone and DST changes.
- JsonUtility: no Dictionary, no polymorphism, no top-level arrays. Stick to ids, numbers, strings, plain lists.
- Float formatting in JsonUtility is culture independent. Do not write your own number formatting.
