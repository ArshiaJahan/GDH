using System.Collections;
using Harness.Puzzle.Sample;
using UnityEngine;

namespace Harness.Puzzle.Tests
{
    /// <summary>IPuzzleInput for the bundled sample game. Copy this class and point it at your own game.</summary>
    public sealed class SampleSokobanInput : IPuzzleInput
    {
        SokobanController controller;

        public int MovesAccepted { get { return controller == null ? 0 : controller.Applied; } }
        public bool IsWon { get { return controller != null && controller.Game != null && controller.Game.IsWon; } }

        public void Load(string levelId, string[] rows)
        {
            var go = new GameObject("Sokoban_" + levelId);
            controller = go.AddComponent<SokobanController>();
            controller.Load(rows);
        }

        public void Send(string move)
        {
            controller.Press(move);
        }

        public IEnumerator Settle()
        {
            int guard = 0;
            while (controller.Pending > 0 && guard++ < 10000) yield return null;
            yield return null;      // let the last move's Update finish
        }
    }
}
