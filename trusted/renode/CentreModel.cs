// CentreModel: the C# corridor centre used for the uv03 fallback measurement (four
// Zephyr controllers on the hub, no fifth Zephyr machine).  It is a UARTBase peer on
// the same UART hub, sends the same SYNC/BCAST frames as the smoke centre and writes
// centre.log and bus.log with virtual microseconds.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class CentreModel : UARTBase, IDoubleWordPeripheral, IKnownSize
    {
        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private long nextSyncUs = 500000;
        private long nextBcastUs = 2000000;
        private int syncN;
        private int bcastN;
        private StreamWriter centreLog;
        private StreamWriter busLog;
        private bool started;

        public CentreModel(IMachine machine) : base(machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "event", 1,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
            timer.Enabled = false;
        }

        public override Bits StopBits => default(Bits);
        public override Parity ParityBit => Parity.None;
        public override uint BaudRate => 115200;
        public long Size => 0x100;
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public override void WriteChar(byte value) { }
        protected override void CharWritten() { }
        protected override void QueueEmptied() { }

        public string LogPath
        {
            get { return centrePath; }
            set
            {
                centrePath = value;
                if (!string.IsNullOrEmpty(value))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(value)));
                    centreLog = new StreamWriter(value, false) { AutoFlush = true };
                }
            }
        }

        public string BusLogPath
        {
            get { return busPath; }
            set
            {
                busPath = value;
                if (!string.IsNullOrEmpty(value))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(value)));
                    busLog = new StreamWriter(value, false) { AutoFlush = true };
                }
            }
        }

        public int Start
        {
            get { return started ? 1 : 0; }
            set { if (!started && value != 0) { started = true; ScheduleNext(); } }
        }

        private string centrePath;
        private string busPath;

        private void ScheduleNext()
        {
            long now = NowUs();
            long due = Math.Min(nextSyncUs, nextBcastUs);
            long delta = due - now;
            if (delta < 1) delta = 1;
            timer.Enabled = false;
            timer.Limit = (ulong)delta;
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            long now = NowUs();
            long due = Math.Min(nextSyncUs, nextBcastUs);
            if (now < due) now = due;
            if (due == nextSyncUs)
            {
                SendSync(now);
                syncN++;
                nextSyncUs += 1000000;
            }
            else
            {
                SendBcast(now);
                bcastN++;
                nextBcastUs = bcastN < 20 ? nextBcastUs + 1000000 : (1L << 60);
            }
            ScheduleNext();
        }

        private void SendSync(long tUs)
        {
            var t = (uint)(tUs / 1000);
            var f = new byte[9];
            f[0] = 0x0F; f[1] = 0x01; f[2] = 4;
            f[3] = (byte)(t >> 24); f[4] = (byte)(t >> 16); f[5] = (byte)(t >> 8); f[6] = (byte)t;
            var crc = Crc(f, 7);
            f[7] = (byte)(crc >> 8); f[8] = (byte)crc;
            Send(f, "SYNC", syncN, tUs);
        }

        private void SendBcast(long tUs)
        {
            var f = new byte[6];
            f[0] = 0x0F; f[1] = 0x02; f[2] = 1; f[3] = 0x00;
            var crc = Crc(f, 4);
            f[4] = (byte)(crc >> 8); f[5] = (byte)crc;
            Send(f, "BCAST", bcastN, tUs);
        }

        private void Send(byte[] frame, string kind, int n, long tUs)
        {
            foreach (var b in frame) TransmitCharacter(b);
            var cyc = (tUs * 168L).ToString(CultureInfo.InvariantCulture);
            if (centreLog != null)
            {
                centreLog.Write("CENTRE ");
                centreLog.Write(kind);
                centreLog.Write(" n=");
                centreLog.Write(n.ToString(CultureInfo.InvariantCulture));
                centreLog.Write(" at=");
                centreLog.Write((tUs / 1000).ToString(CultureInfo.InvariantCulture));
                centreLog.Write(" cyc0=");
                centreLog.Write(cyc);
                centreLog.Write(" cyc1=");
                centreLog.WriteLine(cyc);
            }
            if (busLog != null)
            {
                var hex = BitConverter.ToString(frame).Replace("-", "").ToLowerInvariant();
                busLog.Write(tUs.ToString(CultureInfo.InvariantCulture));
                busLog.Write(" centre ");
                busLog.Write(hex);
                busLog.WriteLine(" crc_ok=1");
            }
        }

        private static ushort Crc(byte[] buf, int len)
        {
            ushort crc = 0xFFFF;
            for (var i = 0; i < len; i++)
            {
                crc ^= (ushort)(buf[i] << 8);
                for (var k = 0; k < 8; k++)
                    crc = (crc & 0x8000) != 0 ? (ushort)((crc << 1) ^ 0x1021) : (ushort)(crc << 1);
            }
            return crc;
        }

        private long NowUs()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        public void Reset() { }
    }
}
