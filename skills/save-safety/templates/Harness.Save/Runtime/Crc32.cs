using System.Text;

namespace Harness.Save
{
    /// <summary>Standard CRC-32 (IEEE 802.3, same as zlib.crc32). Catches truncation and bit rot, not tampering.</summary>
    public static class Crc32
    {
        static readonly uint[] Table = Build();

        static uint[] Build()
        {
            var t = new uint[256];
            for (uint i = 0; i < 256; i++)
            {
                uint c = i;
                for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
                t[i] = c;
            }
            return t;
        }

        public static uint Compute(byte[] data)
        {
            uint c = 0xFFFFFFFFu;
            for (int i = 0; i < data.Length; i++) c = Table[(c ^ data[i]) & 0xFF] ^ (c >> 8);
            return ~c;
        }

        public static string Hex(string text) => Compute(new UTF8Encoding(false).GetBytes(text)).ToString("x8");
    }
}
