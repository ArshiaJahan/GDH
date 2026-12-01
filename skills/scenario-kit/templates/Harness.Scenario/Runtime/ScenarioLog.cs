using System;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace Harness.Scenario
{
    /// <summary>
    /// "[TAG] k=v k=v" log lines that scenario_report.py can check, mirrored to Logs/harness/scenario/&lt;RunId&gt;/scenario.log.
    /// Floats use InvariantCulture "0.######", bools are 1/0, vectors are x,y(,z), strings with spaces are quoted.
    /// </summary>
    public static class ScenarioLog
    {
        static readonly object Gate = new object();
        static string runId;
        static string runDir;

        /// <summary>Folder-safe run id. Default yyyyMMdd-HHmmss at first use. Setting it switches RunDir.</summary>
        public static string RunId
        {
            get
            {
                lock (Gate)
                {
                    if (string.IsNullOrEmpty(runId)) runId = DateTime.Now.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture);
                    return runId;
                }
            }
            set
            {
                lock (Gate)
                {
                    runId = SafeName(value);
                    runDir = null;
                }
            }
        }

        /// <summary>&lt;project&gt;/Logs/harness/scenario/&lt;RunId&gt;/ (created on demand).</summary>
        public static string RunDir
        {
            get
            {
                string id = RunId;
                lock (Gate)
                {
                    if (runDir == null)
                    {
                        string project = Directory.GetParent(Application.dataPath).FullName;
                        runDir = Path.Combine(project, "Logs", "harness", "scenario", id);
                    }
                    Directory.CreateDirectory(runDir);
                    return runDir;
                }
            }
        }

        /// <summary>Builds "[TAG] k1=v1 k2=v2". kv is key, value, key, value ...</summary>
        public static string Line(string tag, params object[] kv)
        {
            if (string.IsNullOrEmpty(tag)) throw new ArgumentException("tag is empty", nameof(tag));
            if (kv != null && kv.Length % 2 != 0) throw new ArgumentException("kv must be key,value pairs (odd count: " + kv.Length + ")", nameof(kv));
            var sb = new StringBuilder();
            sb.Append('[').Append(tag).Append(']');
            if (kv != null)
            {
                for (int i = 0; i < kv.Length; i += 2)
                {
                    sb.Append(' ').Append(Convert.ToString(kv[i], CultureInfo.InvariantCulture)).Append('=').Append(FormatValue(kv[i + 1]));
                }
            }
            return sb.ToString();
        }

        /// <summary>Debug.Log the line and append it to RunDir/scenario.log.</summary>
        public static void Emit(string tag, params object[] kv)
        {
            string line = Line(tag, kv);
            Debug.Log(line);
            try
            {
                string file = Path.Combine(RunDir, "scenario.log");
                lock (Gate) File.AppendAllText(file, line + "\n");
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                Debug.LogWarning("ScenarioLog: could not write scenario.log: " + e.Message);
            }
        }

        internal static string FormatFloat(double v)
        {
            string s = v.ToString("0.######", CultureInfo.InvariantCulture);
            return s == "-0" ? "0" : s;
        }

        internal static string FormatValue(object v)
        {
            switch (v)
            {
                case null: return "null";
                case bool b: return b ? "1" : "0";
                case float f: return FormatFloat(f);
                case double d: return FormatFloat(d);
                case Vector2 v2: return FormatFloat(v2.x) + "," + FormatFloat(v2.y);
                case Vector3 v3: return FormatFloat(v3.x) + "," + FormatFloat(v3.y) + "," + FormatFloat(v3.z);
                case string s: return Quote(s);
                case IFormattable fmt: return fmt.ToString(null, CultureInfo.InvariantCulture); // int, long, uint, enums with format, ...
                default: return Quote(v.ToString());
            }
        }

        static string Quote(string s)
        {
            if (s.Length == 0) return "\"\"";
            bool needs = false;
            foreach (char c in s)
            {
                if (char.IsWhiteSpace(c) || c == '"') { needs = true; break; }
            }
            return needs ? "\"" + s.Replace("\"", "'").Replace("\r", " ").Replace("\n", " ") + "\"" : s;
        }

        public static string SafeName(string s)
        {
            if (string.IsNullOrEmpty(s)) return "run";
            var sb = new StringBuilder(s.Length);
            foreach (char c in s) sb.Append(char.IsLetterOrDigit(c) || c == '-' || c == '_' || c == '.' ? c : '_');
            return sb.ToString();
        }
    }
}
