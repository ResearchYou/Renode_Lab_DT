// BusLogger: a passive UART hub peer that logs every complete frame on the RS-485 hub
// with its virtual receive time, source inferred from the address byte, bytes and CRC.
// It is only used if the hub delivers bytes to a UARTBase peer (preflight decides); the
// fallback is the centre's trusted log plus the raw radio file.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;
using ParityType = Antmicro.Renode.Peripherals.UART.Parity;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class BusLogger : UARTBase, IDoubleWordPeripheral, IKnownSize
    {
        private readonly List<byte> frame = new List<byte>();
        private StreamWriter log;
        private readonly IMachine machine;

        public BusLogger(IMachine machine) : base(machine) { this.machine = machine; }

        public override Bits StopBits => default(Bits);
        public override Parity ParityBit => Parity.None;
        public override uint BaudRate => 115200;
        public long Size => 0x100;
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset() { frame.Clear(); expected = 0; }
        protected override void CharWritten() { }
        protected override void QueueEmptied() { }

        public string LogPath
        {
            get { return logPath; }
            set
            {
                logPath = value;
                if (!string.IsNullOrEmpty(value))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(value)));
                    log = new StreamWriter(value, false) { AutoFlush = true };
                }
            }
        }

        private string logPath;

        public override void WriteChar(byte value)
        {
            frame.Add(value);
            if (frame.Count == 3)
            {
                expected = 3 + value + 2;
            }
            if (expected > 0 && frame.Count >= expected)
            {
                var ok = CheckCrc(frame);
                var src = (frame[0] == 0x10 || frame[0] == 0x11 || frame[0] == 0x12 || frame[0] == 0x13)
                    ? "node" + (frame[0] - 0x10) : "centre";
                var hex = BitConverter.ToString(frame.ToArray()).Replace("-", "").ToLowerInvariant();
                var t = (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
                if (log != null)
                {
                    log.Write(t.ToString(CultureInfo.InvariantCulture));
                    log.Write(' ');
                    log.Write(src);
                    log.Write(' ');
                    log.Write(hex);
                    log.Write(" crc_ok=");
                    log.WriteLine(ok ? "1" : "0");
                }
                frame.Clear();
                expected = 0;
            }
        }

        private int expected;

        private static bool CheckCrc(List<byte> b)
        {
            if (b.Count < 5) return false;
            var n = b[2];
            if (b.Count != 3 + n + 2) return false;
            ushort crc = 0xFFFF;
            for (var i = 0; i < 3 + n; i++)
            {
                crc ^= (ushort)(b[i] << 8);
                for (var k = 0; k < 8; k++)
                    crc = (crc & 0x8000) != 0 ? (ushort)((crc << 1) ^ 0x1021) : (ushort)(crc << 1);
            }
            var raw = (b[3 + n] << 8) | b[4 + n];
            return crc == raw;
        }
    }
}