using System;

namespace Harness.Puzzle.Sample
{
    /// <summary>
    /// Minimal grid-push game used by the parity test template. REPLACE it with the real game: the parity
    /// test only talks to it through IPuzzleInput (Tests/IPuzzleInput.cs), never through this class directly.
    /// Legend: # wall, space floor, . goal, $ box, * box on goal, @ player, + player on goal.
    /// Moves: "U", "D", "L", "R" (the same strings solver.py writes).
    /// </summary>
    public sealed class SokobanGame
    {
        readonly int width, height;
        readonly bool[] wall, goal, box;
        int player;

        public int MoveCount { get; private set; }

        public SokobanGame(string[] rows)
        {
            height = rows.Length;
            width = 0;
            foreach (string r in rows) width = Math.Max(width, r.Length);
            wall = new bool[width * height];
            goal = new bool[width * height];
            box = new bool[width * height];
            player = -1;
            for (int r = 0; r < height; r++)
                for (int c = 0; c < width; c++)
                {
                    char ch = c < rows[r].Length ? rows[r][c] : '#';
                    int i = r * width + c;
                    switch (ch)
                    {
                        case '#': wall[i] = true; break;
                        case '.': goal[i] = true; break;
                        case '$': box[i] = true; break;
                        case '*': box[i] = true; goal[i] = true; break;
                        case '@': player = i; break;
                        case '+': player = i; goal[i] = true; break;
                        case ' ': case '-': case '_': break;
                        default: throw new ArgumentException("unknown level character '" + ch + "'");
                    }
                }
            if (player < 0) throw new ArgumentException("level has no player (@)");
        }

        public bool IsWon
        {
            get
            {
                for (int i = 0; i < box.Length; i++)
                    if (box[i] && !goal[i]) return false;
                return true;
            }
        }

        /// <summary>Try one step. Returns false (and changes nothing) if it is blocked.</summary>
        public bool TryMove(string move)
        {
            int dr = 0, dc = 0;
            switch (move)
            {
                case "U": dr = -1; break;
                case "D": dr = 1; break;
                case "L": dc = -1; break;
                case "R": dc = 1; break;
                default: return false;
            }
            int n = Step(player, dr, dc);
            if (n < 0 || wall[n]) return false;
            if (box[n])
            {
                int b = Step(n, dr, dc);
                if (b < 0 || wall[b] || box[b]) return false;
                box[n] = false;
                box[b] = true;
            }
            player = n;
            MoveCount++;
            return true;
        }

        int Step(int cell, int dr, int dc)
        {
            int r = cell / width + dr, c = cell % width + dc;
            return r < 0 || r >= height || c < 0 || c >= width ? -1 : r * width + c;
        }
    }
}
