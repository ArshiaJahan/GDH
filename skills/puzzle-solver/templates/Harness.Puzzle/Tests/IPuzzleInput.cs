using System.Collections;

namespace Harness.Puzzle.Tests
{
    /// <summary>
    /// The one place you map the parity test to YOUR game. Implement it so that Send() goes through the
    /// same path a player's input takes (input handler, command queue, UI button callback), not through a
    /// debug shortcut that skips game rules. Move names are whatever your rules adapter's moves() returns
    /// ("U","D","L","R" for the bundled grid games, "r,c" for lights_out).
    /// </summary>
    public interface IPuzzleInput
    {
        /// <summary>Build the level in the active test scene. `rows` is the level's ASCII grid (may be null for non-grid games).</summary>
        void Load(string levelId, string[] rows);

        /// <summary>Feed one move through the real input path. May need frames to take effect.</summary>
        void Send(string move);

        /// <summary>Yield until the game has consumed everything sent so far.</summary>
        IEnumerator Settle();

        /// <summary>How many sent moves the game actually accepted (a rejected move means rules differ from the solver).</summary>
        int MovesAccepted { get; }

        /// <summary>The game's own win state.</summary>
        bool IsWon { get; }
    }
}
