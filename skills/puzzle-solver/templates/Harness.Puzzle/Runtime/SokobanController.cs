using System.Collections.Generic;
using UnityEngine;

namespace Harness.Puzzle.Sample
{
    /// <summary>
    /// The sample game's input path: Press() is what a key handler or touch handler would call, and the
    /// move is applied on the next Update (one per frame), like a real frame-driven game.
    /// </summary>
    public sealed class SokobanController : MonoBehaviour
    {
        readonly Queue<string> pending = new Queue<string>();

        public SokobanGame Game { get; private set; }
        public int Applied { get; private set; }
        public int Rejected { get; private set; }
        public int Pending { get { return pending.Count; } }

        public void Load(string[] rows)
        {
            Game = new SokobanGame(rows);
            pending.Clear();
            Applied = 0;
            Rejected = 0;
        }

        public void Press(string move)
        {
            pending.Enqueue(move);
        }

        void Update()
        {
            if (Game == null || pending.Count == 0) return;
            if (Game.TryMove(pending.Dequeue())) Applied++; else Rejected++;
        }
    }
}
