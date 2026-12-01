using System;
using System.IO;
using System.Text;

namespace Harness.Scenario
{
    /// <summary>Per-frame CSV trace at RunDir/&lt;name&gt;.csv. Numbers are written with InvariantCulture "0.######".</summary>
    public sealed class TraceWriter : IDisposable
    {
        readonly StreamWriter writer;
        readonly int columnCount;
        bool disposed;

        public string Path { get; }

        public TraceWriter(string name, params string[] columns)
        {
            if (columns == null || columns.Length == 0) throw new ArgumentException("at least one column is required", nameof(columns));
            columnCount = columns.Length;
            Path = System.IO.Path.Combine(ScenarioLog.RunDir, ScenarioLog.SafeName(name) + ".csv");
            writer = new StreamWriter(Path, false, new UTF8Encoding(false));
            writer.WriteLine(string.Join(",", Array.ConvertAll(columns, Escape)));
        }

        public void Row(params object[] values)
        {
            if (disposed) throw new ObjectDisposedException(nameof(TraceWriter));
            if (values == null || values.Length != columnCount)
                throw new ArgumentException("expected " + columnCount + " values, got " + (values == null ? 0 : values.Length));
            var sb = new StringBuilder();
            for (int i = 0; i < values.Length; i++)
            {
                if (i > 0) sb.Append(',');
                sb.Append(Escape(ScenarioLog.FormatValue(values[i])));
            }
            writer.WriteLine(sb.ToString());
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            writer.Dispose();
        }

        static string Escape(string s)
        {
            if (s.IndexOfAny(new[] { ',', '"', '\n' }) < 0) return s;
            return "\"" + s.Replace("\"", "\"\"") + "\"";
        }
    }
}
