using System;
using System.Collections.Generic;
using System.Globalization;

namespace Harness.Scenario
{
    /// <summary>
    /// Scripted input on simulated time, independent of any input package. Your game code (or a small adapter) reads
    /// Button/ButtonDown/ButtonUp/Axis after the test calls Apply(simulatedTime) once per frame.
    /// Script grammar (lines or ';'; '#' starts a comment; times in seconds):
    ///   0.5 press jump | 0.9 release jump | 1.0 tap fire hold=0.1 | 0 axis move 1
    /// </summary>
    public sealed class InputTimeline
    {
        enum Kind { Press, Release, Axis }

        struct Ev
        {
            public float T; public int Order; public Kind Kind; public string Name; public float Value;
        }

        readonly List<Ev> events = new List<Ev>();
        readonly HashSet<string> held = new HashSet<string>();
        readonly HashSet<string> downNow = new HashSet<string>();
        readonly HashSet<string> upNow = new HashSet<string>();
        readonly Dictionary<string, float> axes = new Dictionary<string, float>();
        int next;
        bool sorted = true;
        int order;

        public float Duration { get; private set; }

        public static InputTimeline Parse(string script)
        {
            var tl = new InputTimeline();
            if (string.IsNullOrEmpty(script)) return tl;
            int lineNo = 0;
            foreach (string rawLine in script.Replace("\r", "").Split('\n'))
            {
                lineNo++;
                string noComment = rawLine;
                int hash = noComment.IndexOf('#');
                if (hash >= 0) noComment = noComment.Substring(0, hash);
                foreach (string stmt in noComment.Split(';'))
                {
                    string s = stmt.Trim();
                    if (s.Length == 0) continue;
                    string[] p = s.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length < 3) throw Bad(lineNo, s, "expected '<t> <verb> <name> ...'");
                    float t = Num(p[0], lineNo, s);
                    string verb = p[1].ToLowerInvariant();
                    string name = p[2];
                    switch (verb)
                    {
                        case "press": tl.Press(t, name); break;
                        case "release": tl.Release(t, name); break;
                        case "tap":
                            float hold = 0.05f;
                            if (p.Length > 3)
                            {
                                if (!p[3].StartsWith("hold=", StringComparison.OrdinalIgnoreCase)) throw Bad(lineNo, s, "tap option must be hold=<seconds>");
                                hold = Num(p[3].Substring(5), lineNo, s);
                            }
                            tl.Tap(t, name, hold);
                            break;
                        case "axis":
                            if (p.Length < 4) throw Bad(lineNo, s, "axis needs a value");
                            tl.Axis(t, name, Num(p[3], lineNo, s));
                            break;
                        default: throw Bad(lineNo, s, "unknown verb '" + p[1] + "' (press, release, tap, axis)");
                    }
                }
            }
            return tl;
        }

        static float Num(string text, int lineNo, string stmt)
        {
            if (!float.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out float f)) throw Bad(lineNo, stmt, "'" + text + "' is not a number");
            return f;
        }

        static FormatException Bad(int lineNo, string stmt, string why) => new FormatException("InputTimeline line " + lineNo + " \"" + stmt + "\": " + why);

        public InputTimeline Press(float t, string button) => Add(t, Kind.Press, button, 1f);
        public InputTimeline Release(float t, string button) => Add(t, Kind.Release, button, 0f);
        public InputTimeline Tap(float t, string button, float hold = 0.05f) { Add(t, Kind.Press, button, 1f); return Add(t + hold, Kind.Release, button, 0f); }
        public InputTimeline Axis(float t, string name, float value) => Add(t, Kind.Axis, name, value);

        InputTimeline Add(float t, Kind kind, string name, float value)
        {
            if (string.IsNullOrEmpty(name)) throw new ArgumentException("name is empty");
            events.Add(new Ev { T = t, Order = order++, Kind = kind, Name = name, Value = value });
            sorted = false;
            if (t > Duration) Duration = t;
            return this;
        }

        void Sort()
        {
            if (sorted) return;
            events.Sort((a, b) => a.T != b.T ? a.T.CompareTo(b.T) : a.Order.CompareTo(b.Order));
            sorted = true;
        }

        /// <summary>Fire every event with time &lt;= t that has not fired yet; recomputes the edge flags.</summary>
        public void Apply(float t)
        {
            Sort();
            downNow.Clear();
            upNow.Clear();
            while (next < events.Count && events[next].T <= t)
            {
                Ev e = events[next++];
                switch (e.Kind)
                {
                    case Kind.Press:
                        if (held.Add(e.Name)) downNow.Add(e.Name);
                        break;
                    case Kind.Release:
                        if (held.Remove(e.Name)) upNow.Add(e.Name);
                        break;
                    default:
                        axes[e.Name] = e.Value;
                        break;
                }
            }
        }

        public bool Button(string b) => held.Contains(b);
        public bool ButtonDown(string b) => downNow.Contains(b);
        public bool ButtonUp(string b) => upNow.Contains(b);
        public float Axis(string name) => axes.TryGetValue(name, out float v) ? v : 0f;

        /// <summary>Back to time zero with nothing held; events are kept.</summary>
        public void Reset()
        {
            next = 0;
            held.Clear(); downNow.Clear(); upNow.Clear(); axes.Clear();
        }
    }
}
