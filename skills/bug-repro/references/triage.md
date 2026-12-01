# Triage by crash class

Start with `log_signature.py <log>`; its `kind` column already separates the classes below.
Everything marked [UNVERIFIED] was written from Unity documentation and field experience, not run here.

## 1. Managed exception (kind: exception / error)
- Read: the exception type, the first message line, the top 3 frames, the first frame under `Assets/` (the suspect).
- Same signature many times = one bug; a different signature right after it is often a consequence (first-fail
  wins: a NullReferenceException in Update after a failed Start is a Start problem).
- Exceptions inside coroutines, `async void` and event callbacks may show a short stack; read the line above the
  header in the log for the caller context.
- `Debug.LogError` groups carry no exception type: the message text is part of the signature (numbers are masked).
- Repro: EditMode if the frames are plain C# without UnityEngine objects, else PlayMode.

## 2. Native crash (kind: native)
Markers: `Crash!!!`, `Caught fatal signal`, `SIGSEGV`, `EXC_BAD_ACCESS`, `Obtained N stack frames`, `Fatal Error!`.
- Read: the lines after the marker (native frames, `UnityPlayer`, `libil2cpp`), the managed stack printed just
  before it, and the last 50 log lines (what the game was doing).
- A crash with a managed frame in `Assets/` right above it often is the trigger (bad pointer from a native plugin
  call, Job/Burst misuse); a crash with no Assets frame points at a plugin, driver or engine bug.
- Editor crash reports: `~/Library/Logs/Unity/Editor.log` (previous session: `Editor-prev.log`) and
  `~/Library/Logs/DiagnosticReports/*.ips` on macOS. [UNVERIFIED for 6000.3 specifics]
- Player: Player.log (macOS `~/Library/Logs/<Company>/<Product>/Player.log`), Windows
  `%USERPROFILE%\AppData\LocalLow\<Company>\<Product>\Player.log`.
- Reproduce with the smallest sequence that reaches the managed frame; if only a device shows it, report
  "not reproducible here" with the symbolicated stack instead of inventing a test.

## 3. Out of memory (kind: oom)
Markers: `Could not allocate memory`, `Out of memory`, `OutOfMemoryException`, `Allocation of N bytes failed`.
- Read: the allocation size (huge = a bad size computation such as an int overflow or negative length; small = the
  heap is exhausted by a leak), the scene and loaded assets in the log before it, memory counters if the game logs them.
- Repro: loop the suspect action in a PlayMode test and assert a bound on `Profiler.GetTotalAllocatedMemoryLong()`
  growth per iteration; the signature is "memory grew by X per iteration". [UNVERIFIED: threshold must be measured per game]

## 4. Hang / freeze (no marker)
- Evidence is the absence of log lines: last log line before the stall, watchdog/ANR text on mobile, a `unity.sh`
  exit 124 (timeout) on a test.
- Read: loops with no yield, `while` waiting on a condition that frame time never changes (e.g. waiting for
  `Time.time` while `timeScale` is 0), deadlocks around `Task.Wait`/`.Result`, domain-reload hangs.
- Repro: run the PlayMode test with a short NUnit `[Timeout(…)]` hint of your own so a hang becomes a red test
  with the message "did not finish in N s"; the signature is that message.

## IL2CPP and symbolication [UNVERIFIED]
- IL2CPP release builds print managed frames without file/line unless built with debug symbols (Development
  Build or `IL2CPP Code Generation` + script debugging). Without lines, `log_signature.py` still groups by method
  name but reports no suspect. Map the method name by search in `Assets/`.
- Android native frames (`#00 pc 000...  /data/app/.../libil2cpp.so`) are symbolicated with the NDK:
  `ndk-stack -sym <path to the build's symbols dir for the matching ABI> -dump logcat.txt`; the symbols come from the
  `*.symbols.zip` Unity writes next to the build (needs "Create symbols.zip" enabled) and must match the exact build.
- iOS/macOS: symbolicate `.ips`/crash reports with the build's dSYM (`atos -o <App>.dSYM/Contents/Resources/DWARF/<App> -arch arm64 -l <load addr> <addr>`).
- Always verify the build number in the report equals the build the symbols belong to; otherwise the mapping is wrong.
