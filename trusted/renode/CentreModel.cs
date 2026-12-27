// CentreModel: the trusted corridor centre, a UARTBase peer on the RS-485 hub.  It plays the
// frames of a plan file (corridor.py plan) and draws nothing:
//   "UVCENTRE 1", "frame <t_us> <KIND> <hex>" in time order, and "END" as the last line.
// At each time it sends the bytes and logs "<t_us> <KIND> <hex>" (centre.log) and
// "<t_us> centre <hex> crc_ok=<0|1>" (bus.log).  Finish() ends both with "<t_us> END".
// A plan that cannot be read ends the run: no default replaces it.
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
        private class Frame
        {
            public long AtUs;
            public string Kind;
            public byte[] Data;
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly Queue<Frame> queue = new Queue<Frame>();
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

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    ParsePlan(File.ReadAllLines(value));
                }
                catch(Exception e)
                {
                    Console.Error.WriteLine("UV PLAN ERROR " + value + ": " + e.Message);
                    Console.Error.Flush();
                    Environment.Exit(4);
                }
            }
        }

        public int Start
        {
            get { return started ? 1 : 0; }
            set { if (!started && value != 0) { started = true; ScheduleNext(); } }
        }

        public void Finish()
        {
            var t = NowUs().ToString(CultureInfo.InvariantCulture);
            foreach(var log in new[] { centreLog, busLog })
            {
                if(log == null) continue;
                log.WriteLine(t + " END");
                log.Close();
            }
            centreLog = null;
            busLog = null;
        }

        private string centrePath;
        private string busPath;
        private string planPath;

        private void ParsePlan(string[] lines)
        {
            if(lines.Length < 2 || lines[0] != "UVCENTRE 1" || lines[lines.Length - 1] != "END")
            {
                throw new InvalidDataException("not a complete UVCENTRE 1 plan");
            }
            long last = 0;
            for(var i = 1; i < lines.Length - 1; i++)
            {
                var w = lines[i].Split(' ');
                if(w.Length != 4 || w[0] != "frame" || w[3].Length % 2 != 0 || w[3].Length == 0)
                {
                    throw new InvalidDataException("line " + (i + 1) + ": " + lines[i]);
                }
                var data = new byte[w[3].Length / 2];
                for(var k = 0; k < data.Length; k++)
                {
                    data[k] = byte.Parse(w[3].Substring(2 * k, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                }
                var at = long.Parse(w[1], NumberStyles.None, CultureInfo.InvariantCulture);
                if(at < last || data.Length < 5)
                {
                    throw new InvalidDataException("line " + (i + 1) + ": " + lines[i]);
                }
                last = at;
                queue.Enqueue(new Frame { AtUs = at, Kind = w[2], Data = data });
            }
        }

        private void ScheduleNext()
        {
            if(queue.Count == 0) { timer.Enabled = false; return; }
            long delta = queue.Peek().AtUs - NowUs();
            if (delta < 1) delta = 1;
            timer.Enabled = false;
            timer.Limit = (ulong)delta;
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            if(queue.Count == 0) return;
            long now = NowUs();
            long due = Math.Max(now, queue.Peek().AtUs);
            while(queue.Count > 0 && queue.Peek().AtUs <= due)
            {
                Send(queue.Dequeue(), now);
            }
            ScheduleNext();
        }

        private void Send(Frame frame, long tUs)
        {
            foreach (var b in frame.Data) TransmitCharacter(b);
            var hex = BitConverter.ToString(frame.Data).Replace("-", "").ToLowerInvariant();
            var t = tUs.ToString(CultureInfo.InvariantCulture);
            var n = frame.Data.Length;
            var ok = Crc(frame.Data, n - 2) == ((frame.Data[n - 2] << 8) | frame.Data[n - 1]);
            centreLog?.WriteLine(t + " " + frame.Kind + " " + hex);
            busLog?.WriteLine(t + " centre " + hex + " crc_ok=" + (ok ? "1" : "0"));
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
