using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    // Level 4: the mock USB HID host together with the power supply. It presents the requests of
    // a script file and cuts the power at a flash operation the script names. It writes what it
    // saw to a file and judges nothing: harness/judge4.py does.
    //
    // Script line: LABEL TOUCH CUTS FRAME. CUTS is "-" or a comma separated list of
    //   op:N:TAG      at the N-th flash operation (a programmed word or an erase)
    //   erase:0:TAG   in the next erase, which then stays half done
    //   word:N:TAG    at the N-th programmed word; erases do not count
    // The first cut of a row is armed when the row is presented, the next one when the power
    // is back. A cut that still waits for an erase lets the cuts of a later row go first. After
    // a cut the unanswered request is presented again.
    public class PowerCutBench : IDoubleWordPeripheral, IKnownSize, IPeripheral
    {
        private const int ReportSize = 64;
        private const long OutBase = 0x100;
        private const long InBase = 0x200;

        private readonly IMachine machine;
        private readonly byte[] outReport = new byte[ReportSize];
        private readonly byte[] inReport = new byte[ReportSize];
        private readonly List<Row> script = new List<Row>();
        private readonly List<Cut> cuts = new List<Cut>();

        private StreamWriter log;
        private Cut armed;
        private int left;
        private int index;
        private bool outReady;
        private bool waiting;
        private bool done;

        public PowerCutBench(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 0x300;

        // The power is off from a cut to the reset. The CPU still finishes its block of
        // instructions in that time: whatever it does then does not count.
        public bool PowerOff { get; private set; }

        // Writes that came between a cut and the reset. They changed nothing; the log says how many.
        public int Late { get; set; }

        // Set by NorSectors: the content of both sectors, for the log.
        public Func<string> Dump { get; set; }

        public void LoadScript(string path, string logPath)
        {
            foreach(var line in File.ReadAllLines(path))
            {
                var part = line.Split(' ');
                if(part.Length != 4 || part[3].Length != 2 * ReportSize)
                {
                    throw new ArgumentException("bad script line: " + line);
                }
                var row = new Row { Touch = part[1] == "1", Frame = new byte[ReportSize] };
                for(var i = 0; i < ReportSize; i++)
                {
                    row.Frame[i] = byte.Parse(part[3].Substring(2 * i, 2), NumberStyles.HexNumber,
                        CultureInfo.InvariantCulture);
                }
                if(part[2] != "-")
                {
                    foreach(var text in part[2].Split(','))
                    {
                        var field = text.Split(':');
                        row.Cuts.Add(new Cut { Kind = field[0], Tag = field[2],
                            Count = int.Parse(field[1], CultureInfo.InvariantCulture) });
                    }
                }
                script.Add(row);
            }
            log = new StreamWriter(logPath, false);
            log.AutoFlush = true;
            Write("SCRIPT rows=" + script.Count);
            Present();
        }

        public void Write(string text)
        {
            if(log != null)
            {
                var us = (long)Math.Round(machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds * 1000.0);
                log.WriteLine(text + " t=" + us.ToString(CultureInfo.InvariantCulture));
            }
        }

        // The script of the run calls this when the planned time is over, whatever the token did.
        public void Finish()
        {
            Write("END");
        }

        // One flash operation is about to happen. True: the power fails in the middle of it; the
        // caller leaves it half done and then calls CutPower.
        public bool Operation(bool erase)
        {
            if(armed == null)
            {
                return false;
            }
            switch(armed.Kind)
            {
            case "op":
                return --left == 0;
            case "erase":
                return erase;
            default:
                return !erase && --left == 0;
            }
        }

        public void CutPower()
        {
            Write("CUT tag=" + armed.Tag + " row=" + (index + 1) + " flash=" + Dump());
            armed = null;
            PowerOff = true;
            machine.RequestReset();
        }

        public void Reset()
        {
            if(!PowerOff)
            {
                return;
            }
            PowerOff = false;
            Write("POWER_ON late=" + Late);
            Late = 0;
            Arm();
            if(!done)
            {
                Present();
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            if(PowerOff || script.Count == 0)
            {
                return 0;
            }
            if(offset == 0)
            {
                return (outReady ? 1u : 0u) | (waiting && script[index].Touch ? 4u : 0u) | (done ? 8u : 0u);
            }
            if(offset >= OutBase && offset < OutBase + ReportSize)
            {
                return BitConverter.ToUInt32(outReport, (int)(offset - OutBase) & ~3);
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(PowerOff)
            {
                return;
            }
            if(offset == 4)
            {
                if((value & 1u) != 0)
                {
                    outReady = false;
                }
                if((value & 2u) != 0 && waiting)
                {
                    TakeAnswer();
                }
            }
            else if(offset >= InBase && offset < InBase + ReportSize)
            {
                Array.Copy(BitConverter.GetBytes(value), 0, inReport, (int)(offset - InBase) & ~3, 4);
            }
        }

        private void TakeAnswer()
        {
            Write("IN row=" + (index + 1) + " frame=" + Hex(inReport));
            waiting = false;
            outReady = false;
            index++;
            if(index < script.Count)
            {
                var next = script[index].Cuts;
                if(armed != null && next.Count > 0 && armed.Kind == "erase" && next[0].Kind != "erase")
                {
                    cuts.Insert(0, armed);
                    cuts.InsertRange(0, next);
                    armed = null;
                }
                else
                {
                    cuts.AddRange(next);
                }
                Arm();
                Present();
                return;
            }
            done = true;
            Write("DONE flash=" + Dump());
        }

        private void Arm()
        {
            if(armed == null && cuts.Count > 0)
            {
                armed = cuts[0];
                cuts.RemoveAt(0);
                left = armed.Count;
            }
        }

        private void Present()
        {
            Array.Copy(script[index].Frame, outReport, ReportSize);
            Array.Clear(inReport, 0, ReportSize);
            outReady = true;
            waiting = true;
            Write("OUT row=" + (index + 1) + " frame=" + Hex(outReport));
        }

        private static string Hex(byte[] buffer)
        {
            var builder = new StringBuilder(buffer.Length * 2);
            foreach(var value in buffer)
            {
                builder.Append(value.ToString("X2"));
            }
            return builder.ToString();
        }

        private class Cut
        {
            public string Kind;
            public int Count;
            public string Tag;
        }

        private class Row
        {
            public bool Touch;
            public byte[] Frame;
            public readonly List<Cut> Cuts = new List<Cut>();
        }
    }

    // Flash sectors 1 and 2 (0x08004000 to 0x0800BFFF) as real NOR flash behaves: programming
    // only clears bits and needs PG in an unlocked FLASH_CR. Memory.MappedMemory takes any store.
    public class NorSectors : IDoubleWordPeripheral, IWordPeripheral, IBytePeripheral, IKnownSize, IPeripheral
    {
        public const int SectorSize = 0x4000;
        private const int MaxLines = 100;
        private const int TornErase = 1024;

        private readonly PowerCutBench bench;
        private readonly byte[] data = new byte[2 * SectorSize];
        private int lines;

        // A sector that was never erased reads 0, as in level 3.
        public NorSectors(PowerCutBench bench)
        {
            this.bench = bench;
            bench.Dump = () => Convert.ToBase64String(data);
        }

        public long Size => 2 * SectorSize;

        public bool Programming { get; set; }

        // The content survives a power cut.
        public void Reset()
        {
            Programming = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            return BitConverter.ToUInt32(data, (int)offset);
        }

        public ushort ReadWord(long offset)
        {
            return BitConverter.ToUInt16(data, (int)offset);
        }

        public byte ReadByte(long offset)
        {
            return data[offset];
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(bench.PowerOff)
            {
                bench.Late++;
                return;
            }
            if(!Programming)
            {
                Violation("no_pg", offset);
                return;
            }
            var old = ReadDoubleWord(offset);
            if(old != 0xFFFFFFFFu)
            {
                Violation("not_erased", offset);
            }
            // An interrupted word is half programmed.
            var torn = bench.Operation(false);
            var stored = old & (torn ? value | 0xFFFF0000u : value);
            Array.Copy(BitConverter.GetBytes(stored), 0, data, (int)offset, 4);
            if(torn)
            {
                bench.CutPower();
            }
        }

        public void WriteWord(long offset, ushort value)
        {
            Narrow(offset);
        }

        public void WriteByte(long offset, byte value)
        {
            Narrow(offset);
        }

        public void Erase(int sector)
        {
            var torn = bench.Operation(true);
            if(lines < MaxLines)
            {
                lines++;
                bench.Write("ERASE sector=" + sector + " cut=" + (torn ? 1 : 0) + " before=" + bench.Dump());
            }
            var start = (sector - 1) * SectorSize;
            for(var i = 0; i < SectorSize; i++)
            {
                // Interrupted: the first 1 KiB is blank, further on only the low 16 bits of
                // each word are. No record of the sector is valid any more.
                if(!torn || i < TornErase || i % 4 < 2)
                {
                    data[start + i] = 0xFF;
                }
            }
            if(torn)
            {
                bench.CutPower();
            }
        }

        public void Violation(string kind, long offset)
        {
            if(lines < MaxLines)
            {
                lines++;
                bench.Write("VIOLATION kind=" + kind + " offset=" + offset);
            }
        }

        private void Narrow(long offset)
        {
            if(!bench.PowerOff)
            {
                Violation("narrow", offset);
            }
        }
    }

    // The part of the STM32F4 flash interface the given driver uses.
    public class NorController : IDoubleWordPeripheral, IKnownSize, IPeripheral
    {
        private const uint Lock = 1u << 31;
        private const uint Start = 1u << 16;
        private const uint MassErase = 1u << 2;
        private const uint SectorErase = 1u << 1;
        private const uint Program = 1u << 0;

        private readonly PowerCutBench bench;
        private readonly NorSectors sectors;
        private uint control = Lock;
        private bool firstKey;

        public NorController(PowerCutBench bench, NorSectors sectors)
        {
            this.bench = bench;
            this.sectors = sectors;
        }

        public long Size => 0x400;

        public void Reset()
        {
            control = Lock;
            firstKey = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            // Everything else reads 0: FLASH_SR never shows busy or an error.
            return offset == 0x10 ? control : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(bench.PowerOff)
            {
                bench.Late++;
                return;
            }
            if(offset == 0x04)
            {
                if(firstKey && value == 0xCDEF89ABu)
                {
                    control &= ~Lock;
                }
                firstKey = value == 0x45670123u;
            }
            if(offset != 0x10 || (control & Lock) != 0)
            {
                return;
            }
            control = value & ~Start;
            sectors.Programming = (value & (Program | SectorErase | MassErase | Lock)) == Program;
            if((value & Start) == 0)
            {
                return;
            }
            var sector = (int)((value >> 3) & 0xF);
            if((value & (SectorErase | MassErase)) == SectorErase && (sector == 1 || sector == 2))
            {
                sectors.Erase(sector);
            }
            else
            {
                sectors.Violation("erase_elsewhere", sector);
            }
        }
    }
}
