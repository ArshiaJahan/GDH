using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using Harness.Scenario;
using Harness.Scenario.Tests;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace Harness.Puzzle.Tests
{
    /// <summary>
    /// Solver-vs-game parity. For every level in the solution files written by
    ///   solver.py solve levels.json --rules <game> --json Assets/Harness/Puzzle/Tests/Solutions/<name>.json
    /// it builds the level in the real game, feeds the solver's moves through the game's real input path
    /// (IPuzzleInput) and asserts: every move is accepted, the game is NOT won before the last move, and it IS
    /// won after it. A failure means the solver's rules and the game's rules disagree.
    /// Override the folder with the PUZZLE_SOLUTIONS environment variable (a file or a directory).
    /// </summary>
    public class PuzzleParityTest : ScenarioFixture
    {
        [Serializable] class SolutionFile { public string format; public string game; public Entry[] levels; }
        [Serializable] class Entry { public string id; public string[] rows; public string solvable; public string[] solution; }

        // Replace with your own adapter.
        static IPuzzleInput CreateInput() { return new SampleSokobanInput(); }

        static string SolutionsPath()
        {
            string env = Environment.GetEnvironmentVariable("PUZZLE_SOLUTIONS");
            if (!string.IsNullOrEmpty(env)) return env;
            return Path.Combine(Application.dataPath, "Harness/Puzzle/Tests/Solutions");
        }

        static IEnumerable<Entry> LoadEntries()
        {
            string p = SolutionsPath();
            var files = new List<string>();
            if (File.Exists(p)) files.Add(p);
            else if (Directory.Exists(p)) files.AddRange(Directory.GetFiles(p, "*.json"));
            files.Sort(StringComparer.Ordinal);
            foreach (string f in files)
            {
                SolutionFile sf = JsonUtility.FromJson<SolutionFile>(File.ReadAllText(f));
                if (sf == null || sf.levels == null) continue;
                foreach (Entry e in sf.levels) yield return e;
            }
        }

        public static IEnumerable<string> LevelIds()
        {
            foreach (Entry e in LoadEntries()) yield return e.id;
        }

        [UnityTest]
        public IEnumerator SolverSolutionWinsInGame([ValueSource(nameof(LevelIds))] string levelId)
        {
            Entry entry = null;
            foreach (Entry e in LoadEntries()) if (e.id == levelId) { entry = e; break; }
            Assert.IsNotNull(entry, "level " + levelId + " not found in " + SolutionsPath());
            if (entry.solvable != "yes" || entry.solution == null)
                Assert.Ignore("level " + levelId + " is " + entry.solvable + " in the solver; no solution to replay");
            Assert.IsNotNull(entry.rows, "solution file has no rows for " + levelId + " (non-grid level: extend IPuzzleInput.Load)");

            IPuzzleInput input = CreateInput();
            input.Load(levelId, entry.rows);
            Assert.IsFalse(input.IsWon, levelId + ": game starts already won, solver said it needs " + entry.solution.Length + " moves");

            for (int i = 0; i < entry.solution.Length; i++)
            {
                input.Send(entry.solution[i]);
                yield return input.Settle();
                Assert.AreEqual(i + 1, input.MovesAccepted,
                    levelId + ": game rejected move " + (i + 1) + " '" + entry.solution[i] + "' (rules differ from the solver)");
                if (i < entry.solution.Length - 1)
                    Assert.IsFalse(input.IsWon, levelId + ": game was already won after move " + (i + 1) + " of " + entry.solution.Length);
            }

            Assert.IsTrue(input.IsWon, levelId + ": game is not won after the solver's " + entry.solution.Length + " moves");
            ScenarioLog.Emit("PUZZLE", "level", levelId, "solved", 1, "moves", entry.solution.Length);
        }
    }
}
