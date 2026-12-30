// CargoBench: the trusted side of CargoLog (docs/TRUSTED.md): the flash chip CN128 and the bench.
//
//   machine LoadPlatformDescriptionFromString "bench: Miscellaneous.CargoBench @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//   machine LoadPlatformDescriptionFromString "cn128: Miscellaneous.CN128 @ spi1"
//   machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> cn128@0 }"
//   sysbus.bench LogPath / ChipLogPath / ImagePath / TracePath, then sysbus.bench Plan "plan.txt"
//
// CargoBench owns the array, the plan, the log, the request loop and the data of each write; it
// draws nothing that the plan holds (tools/gen_plan.py writes it from cargo.draw).  CN128 is the
// SPI front end: frames and commands, nothing else.  The order of the tests in a program and an
// erase, the spacing of cuts and failures, order and wording of cargo.log: cargo.py's Chip and
// fly (trusted/model/cargo.py).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.SPI;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class CargoBench : IDoubleWordPeripheral, IKnownSize
    {
        public const int PageSize = 256, PagesPerSector = 16, Sectors = 16, Pages = Sectors * PagesPerSector;
        public const int Size8 = Pages * PageSize, Lpns = 96, DataLen = 192, MarkAt = 255;
        private const int Prot = 248, EccEnd = 250;
        private const long ProgBusyUs = 400, EraseBusyUs = 5000, CutAfterUs = 200, EraseCutAfterUs = 2500;
        private const long GapUs = 1000, StampUs = 100000, ReadyUs = 1000000;
        // an unanswered request is dropped after this long; level 2 waits longer, so that a firmware
        // that sleeps the datasheet's 400 ms per erase is measured (answer-time), not dropped
        private const long GiveUpUs1 = 500000, GiveUpUs2 = 2000000;
        private const long RunLimitUs1 = 20000000, RunLimitUs2 = 60000000;    // virtual; then GIVEUP
        private const int GiveUpAfter = 3, Quiet = 40;    // programs between a cut or failure and the next
        private static readonly uint[] CrcTable = MakeCrcTable();
        private static readonly int[] Positions = MakePositions();
        private static readonly string[] StatusNames = { "done", "data", "empty", "damaged", "full" };

        private enum Next { Offer, ReadyTimeout, GiveUp }

        public CargoBench(IMachine machine)
        {
            this.machine = machine;
            busyTimer = NewTimer("busy", WorkMode.OneShot);
            busyTimer.LimitReached += OnBusyEnd;
            loopTimer = NewTimer("loop", WorkMode.OneShot);
            loopTimer.LimitReached += OnLoopTimer;
            stampTimer = NewTimer("stamp", WorkMode.Periodic);
            stampTimer.LimitReached += OnStamp;
            for(var i = 0; i < Pages; i++)
            {
                array[i] = Blank();
            }
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x1000;

        public string LogPath { get; set; }
        public string ChipLogPath { get; set; }
        public string ImagePath { get; set; }
        public string TracePath { get; set; }     // host and firmware timing, not evidence

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    LoadPlan(value);
                    cpu = machine.SystemBus.GetCPUs().First();
                    syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
                    log = NewWriter(LogPath);
                    chipLog = NewWriter(ChipLogPath);
                    if(!string.IsNullOrEmpty(TracePath)) trace = NewWriter(TracePath);
                }
                catch(Exception e)
                {
                    Console.Error.WriteLine("CARGO BENCH ERROR " + value + ": " + e);
                    Console.Error.Flush();
                    Environment.Exit(4);
                }
                rng = new Random(unchecked(seed * 77 + level));
                Write("0 MODEL cargolog 1 level=" + level + " seed=" + seed);
                stampTimer.Limit = StampUs;
                stampTimer.Value = 0;
                stampTimer.Enabled = true;
                Schedule(Next.ReadyTimeout, ReadyUs);
                Trace(0, "BOOT");
            }
        }

        // Every reset of the machine.  The array, the logs, the plan and the loop live through it.
        // A reset the firmware asks for leaves the chip its supply: a program or erase in progress
        // ends at its time; the open request counts as unanswered and is dropped when its time is up;
        // the wait for READY is not started again.
        public void Reset()
        {
            IRQ.Set(false);
            if(log == null || finished) return;
            ready = false;
            status = 0;
            Array.Clear(dataOut, 0, dataOut.Length);
            var t = Now();
            if(dead)
            {
                dead = false;
                busyTimer.Enabled = false;
                pending = null;
                wel = fail = false;
                Write(t + " BOOT");
                Trace(t, "BOOT");
                Schedule(Next.ReadyTimeout, ReadyUs);
                return;
            }
            Write(t + " SELFRESET");     // not a cut of the bench's: the firmware asked for it
            if(open && !lost)
            {
                lost = true;
                silent++;
                Advance(false);
            }
            else if(!open && loopNext == Next.Offer)
            {
                loopTimer.Enabled = false;      // the next READY offers again
            }
        }

        // ---- the chip, called by CN128 ---------------------------------------------------------

        public bool Dead => dead;
        public bool Busy => pending != null || dead;
        public bool WriteEnabled => wel;
        public bool Failed => fail;

        public byte ReadByte(int address)
        {
            address %= Size8;
            return array[address / PageSize][address % PageSize];
        }

        public void WriteEnable()
        {
            wel = true;
        }

        public void ChipNote(string text)
        {
            if(chipLog == null) return;
            chipLog.Write(Sync() + " " + text + "\n");
        }

        public void Program(int page, byte[] data)
        {
            if(log == null || finished) return;
            var t = Sync();
            if(!wel)
            {
                ChipNote("IGNORED program page=" + page + " reason=no-write-enable");
                return;
            }
            var sector = page / PagesPerSector;
            programs++;
            var mark = page % PagesPerSector == 0 && IsMark(data);
            Write(t + " PROG page=" + page + " blank=" + (IsBlank(array[page]) ? 1 : 0) + " mark=" + (mark ? 1 : 0) +
                  " bad=" + (Marked(sector) ? 1 : 0));
            fail = false;
            var op = new Operation { Page = page, Data = data, Cut = CutForProgram(), Mark = mark };
            if(op.Cut < 0 && !mark)
            {
                if(factoryBad.Contains(sector))
                {
                    op.Junk = true;
                }
                else if(failed.Contains(sector))
                {
                    op.Fail = true;                 // nothing more is written
                }
                else if(progFail > 0 && programs >= progFail && page % PagesPerSector >= 10 && Calm())
                {
                    progFail = 0;
                    quietFrom = programs;
                    failed.Add(sector);
                    op.Junk = op.Fail = true;
                }
            }
            pending = op;
            Start(busyTimer, op.Cut >= 0 ? CutAfterUs : ProgBusyUs);
        }

        public void Erase(int sector)
        {
            if(log == null || finished) return;
            var t = Sync();
            if(!wel)
            {
                ChipNote("IGNORED erase sector=" + sector + " reason=no-write-enable");
                return;
            }
            erases++;
            var used = false;
            for(var i = 0; i < PagesPerSector; i++) used |= !IsBlank(array[sector * PagesPerSector + i]);
            Write(t + " ERASE sector=" + sector + " used=" + (used ? 1 : 0) + " bad=" + (Marked(sector) ? 1 : 0));
            fail = false;
            var op = new Operation { Erase = true, Page = sector, Cut = -1 };
            if(eraseCuts.Count > 0 && erases >= eraseCuts[0] && Calm())
            {
                eraseCuts.RemoveAt(0);
                quietFrom = programs;
                op.Cut = 0;
            }
            else if(failed.Contains(sector))
            {
                op.Fail = true;
            }
            else if(eraseFail > 0 && erases >= eraseFail && Calm())
            {
                eraseFail = 0;
                quietFrom = programs;
                failed.Add(sector);
                op.Fail = true;
            }
            pending = op;
            Start(busyTimer, op.Cut >= 0 ? EraseCutAfterUs : EraseBusyUs);
        }

        // May the next cut or failure happen?  Level 2 spaces them: each can cost a sector.
        private bool Calm()
        {
            return guard < 0 && (level == 1 || programs >= quietFrom + Quiet);
        }

        // cargo.Chip._cut_for_program: the bytes this program gets before the supply goes, or -1.
        private int CutForProgram()
        {
            if(countdownSet) countdown--;
            if(!Calm()) return -1;
            if(countdownSet && countdown <= 0)
            {
                countdownSet = false;
                return countdownBytes;
            }
            if(progCuts.Count > 0 && programs >= progCuts[0].Key)
            {
                var n = progCuts[0].Value;
                progCuts.RemoveAt(0);
                return n;
            }
            return -1;
        }

        // The end of the busy time, or the cut inside it.
        private void OnBusyEnd()
        {
            busyTimer.Enabled = false;
            if(pending == null || dead) return;
            var t = Sync();
            if(pending.Cut >= 0)
            {
                CutOperation(t);
                return;
            }
            Complete(t);
        }

        private void Complete(long t)
        {
            var op = pending;
            pending = null;
            wel = false;
            fail = op.Fail;
            if(op.Erase)
            {
                if(!op.Fail)
                {
                    for(var i = 0; i < PagesPerSector; i++) Set(op.Page * PagesPerSector + i, Blank());
                }
                Write(t + " EDONE sector=" + op.Page + " fail=" + (op.Fail ? 1 : 0));
                if(!op.Fail && lateCuts.Count > 0 && erases >= lateCuts[0].Item1)
                {
                    countdownSet = true;
                    countdown = lateCuts[0].Item2;
                    countdownBytes = lateCuts[0].Item3;
                    lateCuts.RemoveAt(0);
                }
                return;
            }
            if(op.Junk)
            {
                Set(op.Page, Junk());
            }
            else if(!op.Fail)
            {
                Set(op.Page, And(array[op.Page], op.Data, PageSize));
            }
            Write(t + " PDONE page=" + op.Page + " fail=" + (op.Fail ? 1 : 0));
        }

        private byte[] Junk()
        {
            var junk = new byte[EccEnd];
            rng.NextBytes(junk);
            var page = Blank();
            Array.Copy(junk, page, EccEnd);
            return page;
        }

        private void CutOperation(long t)
        {
            var op = pending;
            pending = null;
            if(!op.Erase)
            {
                quietFrom = programs;
                Set(op.Page, And(array[op.Page], op.Data, op.Cut));
                SupplyOff(t, "prog");
                return;
            }
            // half an erase: every page unreadable, the mark as it was
            var first = op.Page * PagesPerSector;
            var mark = array[first][MarkAt];
            for(var i = 0; i < PagesPerSector; i++)
            {
                var junk = Junk();
                if(i == 0) junk[MarkAt] = mark;
                Set(first + i, junk);
            }
            var blank = 0;
            var good = 0;
            var behind = 0;      // pages with anything but FF in bytes 250..254, or 255 behind page 0
            for(var i = 0; i < PagesPerSector; i++)
            {
                var p = array[first + i];
                if(IsBlank(p)) blank++;
                if(Decode(first + i).Good) good++;
                for(var k = EccEnd; k < PageSize; k++)
                {
                    if(p[k] != 0xFF && !(i == 0 && k == MarkAt)) { behind++; break; }
                }
            }
            ChipNote("ERASE_CUT sector=" + op.Page + " pages=" + PagesPerSector + " blank=" + blank + " good=" + good +
                     " written_behind_249=" + behind + " byte255_before=0x" + mark.ToString("x2") +
                     " byte255_after=0x" + array[first][MarkAt].ToString("x2"));
            SupplyOff(t, "erase");
        }

        private void SupplyOff(long t, string during)
        {
            var mounting = !ready;
            Write(t + " CUT during=" + during);
            dead = true;
            ready = false;
            wel = false;
            IRQ.Set(false);
            loopTimer.Enabled = false;
            // what the cut does to the loop: an open request is dropped, a sweep starts after it; a
            // cut in a mount (no request open) changes nothing
            if(open && !lost)
            {
                open = false;
                Advance(true);
            }
            else if(!mounting)
            {
                sweeping = true;
                sweepAt = 0;
            }
            open = lost = false;
            machine.RequestReset();
        }

        private void Set(int page, byte[] bytes)
        {
            array[page] = bytes;
            decoded[page] = null;
        }

        private bool Marked(int sector)
        {
            return array[sector * PagesPerSector][MarkAt] != 0xFF;
        }

        // ---- the bench: registers ----------------------------------------------------------------

        // 0x00 id; 0x04 W ready; 0x08 request number (0: none); 0x0C op (1 write, 2 read);
        // 0x10 page; 0x14 W interrupt acknowledge; 0x20 W status; 0x24 W commit (the request's
        // number); 0x100..0x1BF data of the request; 0x200..0x2BF W data of the answer.
        public uint ReadDoubleWord(long offset)
        {
            if(dead || log == null) return 0;
            if(offset == 0x00) return 0x43310001;
            if(offset == 0x08) return open && !lost ? (uint)number : 0u;
            if(offset == 0x0C) return isWrite ? 1u : 2u;
            if(offset == 0x10) return (uint)lpn;
            if(offset >= 0x100 && offset < 0x100 + DataLen) return BitConverter.ToUInt32(dataIn, (int)(offset - 0x100));
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(dead || log == null || finished) return;
            var t = Sync();
            if(offset >= 0x200 && offset < 0x200 + DataLen)
            {
                Array.Copy(BitConverter.GetBytes(value), 0, dataOut, offset - 0x200, 4);
                return;
            }
            switch(offset)
            {
            case 0x04:
                if(ready) return;
                ready = true;
                Write(t + " READY");
                Trace(t, "READY");
                if(!open && !finishing) Schedule(Next.Offer, GapUs);
                return;
            case 0x14:
                IRQ.Set(false);
                return;
            case 0x20:
                status = value;
                return;
            case 0x24:
                Answer(t, (long)value);
                return;
            }
        }

        private void Answer(long t, long n)
        {
            var name = status < StatusNames.Length ? StatusNames[status] : "other";
            var isOpen = open && !lost && n == number;
            var write = isOpen && isWrite;
            var crc = write ? Crc(dataIn, 0, DataLen) : name == "data" ? Crc(dataOut, 0, DataLen) : 0u;
            var stored = !write || (name == "done" && Holds(lpn, crc));
            Write(t + " ANS n=" + n + " st=" + name + " crc=" + crc + " stored=" + (stored ? 1 : 0));
            Array.Clear(dataOut, 0, dataOut.Length);
            status = 0;
            if(write && name == "done" && lpn == guard) guard = -1;
            if(!isOpen) return;          // written, and the loop stays where it is
            Trace(t, "ANS n=" + n);
            open = false;
            silent = 0;
            loopTimer.Enabled = false;
            var cutHere = !sweeping && cutAfter.Contains(at);
            Advance(cutHere);
            if(cutHere)
            {
                // supply off between requests: a program in flight ends (or is cut, if it is one
                // of the plan's) first, as in cargo.fly's sync
                busyTimer.Enabled = false;
                if(pending != null && pending.Cut >= 0)
                {
                    CutOperation(t);
                    return;
                }
                if(pending != null) Complete(t);
                SupplyOff(t, "idle");
                return;
            }
            Schedule(Next.Offer, GapUs);
        }

        // ---- the loop: the script, a sweep of all pages after every cut and at the end -----------

        // The open (or just answered) request is behind us.  cut: the supply went inside it.
        private void Advance(bool cut)
        {
            if(sweeping)
            {
                if(cut) sweepAt = 0;
                else if(++sweepAt == Lpns)
                {
                    sweeping = false;
                }
                return;
            }
            at++;
            if(cut)
            {
                sweeping = true;
                sweepAt = 0;
            }
        }

        private void OnLoopTimer()
        {
            loopTimer.Enabled = false;
            if(finished || dead) return;
            var t = Sync();
            switch(loopNext)
            {
            case Next.Offer:
                Offer(t);
                return;
            case Next.ReadyTimeout:
                if(!open) Offer(t);
                return;
            case Next.GiveUp:
                IRQ.Set(false);
                open = false;
                if(!lost)
                {
                    silent++;
                    Advance(false);
                }
                lost = false;           // a request lost in a self-reset has been counted already
                Offer(t);
                return;
            }
        }

        private void Offer(long t)
        {
            if(silent >= GiveUpAfter)      // in a sweep too: the bench always ends the run
            {
                Write(t + " GIVEUP");
                Finish();
                return;
            }
            if(!sweeping && at == script.Count)
            {
                if(finalSwept)
                {
                    Finish();
                    return;
                }
                finalSwept = true;
                sweeping = true;
                sweepAt = 0;
            }
            var index = -1;
            if(sweeping)
            {
                isWrite = false;
                lpn = sweepAt;
            }
            else
            {
                index = at;
                if(flips.TryGetValue(at, out var f))
                {
                    Flip(t, f.Item1, f.Item2, f.Item3);
                }
                isWrite = script[at].Item1 == 'W';
                lpn = script[at].Item2;
            }
            number++;
            Array.Clear(dataIn, 0, DataLen);
            if(isWrite) Generate(number, dataIn);
            open = true;
            Write(t + " REQ n=" + number + " i=" + index + " op=" + (isWrite ? "W" : "R") + " lpn=" + lpn +
                  " crc=" + (isWrite ? Crc(dataIn, 0, DataLen) : 0u));
            Trace(t, "REQ n=" + number);
            IRQ.Set(true);
            Schedule(Next.GiveUp, level == 1 ? GiveUpUs1 : GiveUpUs2);
        }

        // The data of write request n: a generator of the bench's own (splitmix64 of seed, n).
        private void Generate(int n, byte[] into)
        {
            var x = unchecked((ulong)seed * 0x9E3779B97F4A7C15UL + (ulong)n * 0xD1B54A32D192ED03UL);
            for(var i = 0; i < DataLen; i += 8)
            {
                var z = unchecked(x += 0x9E3779B97F4A7C15UL);
                z = unchecked((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL);
                z = unchecked((z ^ (z >> 27)) * 0x94D049BB133111EBUL);
                z ^= z >> 31;
                Array.Copy(BitConverter.GetBytes(z), 0, into, i, 8);
            }
        }

        // Flip bits of every copy the depot would take for `page`, `bits` wrong in all.
        private void Flip(long t, int page, int bits, string field)
        {
            if(pending != null && pending.Cut < 0)
            {
                busyTimer.Enabled = false;
                Complete(t);
            }
            var best = -1;
            long bestSeq = -1;
            for(var i = 0; i < Pages; i++)
            {
                var d = Decode(i);
                if(d.Good && d.Lpn == page && d.Seq > bestSeq)
                {
                    best = i;
                    bestSeq = d.Seq;
                }
            }
            if(best < 0) return;
            var want = Pack(page, (uint)bestSeq, Decode(best).Data);
            int lo, hi;
            switch(field)
            {
            case "lpn": lo = 0; hi = 2; break;
            case "seq": lo = 2; hi = 6; break;
            case "data": lo = 6; hi = 198; break;
            case "crc": lo = 198; hi = 202; break;
            default: lo = 248; hi = 250; break;
            }
            var where = new List<int> { rng.Next(lo * 8, hi * 8 - (field == "ecc" ? 4 : 0)) };
            while(where.Count < bits)
            {
                var b = rng.Next(6 * 8, 198 * 8);
                if(!where.Contains(b)) where.Add(b);
            }
            var copies = new List<int>();
            for(var i = 0; i < Pages; i++)
            {
                var d = Decode(i);
                if(d.Good && d.Lpn == page && d.Seq == bestSeq) copies.Add(i);
            }
            foreach(var i in copies)
            {
                var copy = (byte[])array[i].Clone();
                var have = 0;
                for(var k = 0; k < EccEnd; k++) have += BitCount(copy[k] ^ want[k]);
                foreach(var b in where)
                {
                    if(have >= bits) break;
                    if((((copy[b / 8] ^ want[b / 8]) >> (b % 8)) & 1) == 0)
                    {
                        copy[b / 8] ^= (byte)(1 << (b % 8));
                        have++;
                    }
                }
                Set(i, copy);
            }
            if(bits == 2) guard = page;
            Write(t + " FLIP lpn=" + page + " bits=" + bits + " field=" + field);
        }

        private bool Holds(int page, uint crc)
        {
            for(var i = 0; i < Pages; i++)
            {
                var d = Decode(i);
                if(d.Good && d.Lpn == page && d.Crc == crc) return true;
            }
            return false;
        }

        private void Finish()
        {
            finishing = true;
            open = lost = false;
            IRQ.Set(false);
            loopTimer.Enabled = false;
        }

        // Every 100 ms of the machine's clock; the run ends on the first after the last sweep.
        private void OnStamp()
        {
            if(finished) return;
            stamps++;
            var t = stamps * StampUs;
            Write(t + " STAMP");
            if(!finishing && t >= (level == 1 ? RunLimitUs1 : RunLimitUs2))
            {
                Write(t + " GIVEUP");
                Finish();
            }
            if(!finishing) return;
            if(pending != null && pending.Cut < 0)
            {
                busyTimer.Enabled = false;
                Complete(t);
            }
            Write(t + " END");
            finished = true;
            stampTimer.Enabled = false;
            busyTimer.Enabled = false;
            var image = new byte[Size8];
            for(var i = 0; i < Pages; i++) Array.Copy(array[i], 0, image, i * PageSize, PageSize);
            File.WriteAllBytes(ImagePath, image);
            log.Flush();
            chipLog.Flush();
            trace?.Flush();
            Console.WriteLine("CARGO_BENCH_END t=" + t + " requests=" + number);
            Console.Out.Flush();
            cpu.GetType().GetProperty("IsHalted").SetValue(cpu, true, null);    // nothing more runs; the script's RunFor ends quickly
        }

        // ---- the page format (cargo.py: ecc, correct, pack, check) ---------------------------------

        private class Decoded
        {
            public bool Good;
            public int Lpn;
            public long Seq;
            public byte[] Data;
            public uint Crc;
        }

        private Decoded Decode(int page)
        {
            var d = decoded[page];
            if(d != null) return d;
            d = new Decoded();
            var raw = array[page];
            if(!IsBlank(raw))
            {
                var p = (byte[])raw.Clone();
                if(Correct(p))
                {
                    var l = p[0] | p[1] << 8;
                    if(l < Lpns && Crc(p, 0, 198) == BitConverter.ToUInt32(p, 198))
                    {
                        d.Good = true;
                        d.Lpn = l;
                        d.Seq = BitConverter.ToUInt32(p, 2);
                        d.Data = p.Skip(6).Take(DataLen).ToArray();
                        d.Crc = Crc(d.Data, 0, DataLen);
                    }
                }
            }
            decoded[page] = d;
            return d;
        }

        private static int Syndrome(byte[] p, out int ones)
        {
            var s = 0;
            ones = 0;
            for(var i = 0; i < Prot * 8; i++)
            {
                if((p[i >> 3] >> (i & 7) & 1) != 0)
                {
                    s ^= Positions[i];
                    ones++;
                }
            }
            return s;
        }

        private static int BitCount(int x)
        {
            var n = 0;
            for(; x != 0; x &= x - 1) n++;
            return n;
        }

        // Put one flipped bit right in place; false: damaged.
        private static bool Correct(byte[] page)
        {
            var word = page[Prot] | page[Prot + 1] << 8;
            var stored = word & 0x7FF;
            var s = Syndrome(page, out var ones) ^ stored;
            var parity = (ones + BitCount(stored) + (word >> 11 & 1)) & 1;
            if(parity == 0) return s == 0;
            if((s & (s - 1)) == 0) return true;
            var i = Array.BinarySearch(Positions, s);
            if(i < 0) return false;
            page[i >> 3] ^= (byte)(1 << (i & 7));
            return true;
        }

        private static byte[] Pack(int lpn, uint seq, byte[] data)
        {
            var page = Blank();
            page[0] = (byte)lpn;
            page[1] = (byte)(lpn >> 8);
            Array.Copy(BitConverter.GetBytes(seq), 0, page, 2, 4);
            Array.Copy(data, 0, page, 6, DataLen);
            Array.Copy(BitConverter.GetBytes(Crc(page, 0, 198)), 0, page, 198, 4);
            var s = Syndrome(page, out var ones);
            var p = (ones + BitCount(s)) & 1;
            var word = 0xF000 | p << 11 | s;
            page[Prot] = (byte)word;
            page[Prot + 1] = (byte)(word >> 8);
            return page;
        }

        private static int[] MakePositions()
        {
            var pos = new int[Prot * 8];
            var n = 0;
            for(var p = 3; n < pos.Length; p++)
            {
                if((p & (p - 1)) != 0) pos[n++] = p;
            }
            return pos;
        }

        private static uint[] MakeCrcTable()
        {
            var table = new uint[256];
            for(uint i = 0; i < 256; i++)
            {
                var c = i;
                for(var k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
                table[i] = c;
            }
            return table;
        }

        private static uint Crc(byte[] b, int from, int count)
        {
            var c = 0xFFFFFFFFu;
            for(var i = from; i < from + count; i++) c = CrcTable[(c ^ b[i]) & 0xFF] ^ (c >> 8);
            return ~c;
        }

        private static byte[] Blank()
        {
            var p = new byte[PageSize];
            for(var i = 0; i < p.Length; i++) p[i] = 0xFF;
            return p;
        }

        private static bool IsBlank(byte[] p)
        {
            return p.All(b => b == 0xFF);
        }

        private static bool IsMark(byte[] p)
        {
            for(var i = 0; i < PageSize; i++)
            {
                if(p[i] != (i == MarkAt ? 0x00 : 0xFF)) return false;
            }
            return true;
        }

        // The first n bytes of data programmed over old (bits only clear), the rest as it was.
        private static byte[] And(byte[] old, byte[] data, int n)
        {
            var p = (byte[])old.Clone();
            for(var i = 0; i < n; i++) p[i] &= data[i];
            return p;
        }

        // ---- plan, log, time -------------------------------------------------------------------

        private void LoadPlan(string path)
        {
            var text = File.ReadAllLines(path);
            if(text.Length < 4 || text[0] != "CLPLAN 1" || text[text.Length - 1] != "END")
            {
                throw new InvalidDataException("not a complete CLPLAN 1 plan");
            }
            for(var i = 1; i < text.Length - 1; i++)
            {
                var w = text[i].Split(' ');
                switch(w[0])
                {
                case "level": level = Number(w[1]); break;
                case "seed": seed = Number(w[1]); break;
                case "factory_bad": factoryBad.Add(Number(w[1])); break;
                case "op":
                    if(w[1] != "W" && w[1] != "R") throw new InvalidDataException(text[i]);
                    script.Add(Tuple.Create(w[1][0], Number(w[2])));
                    break;
                case "flip":
                    if(w[3] != "1" && w[3] != "2") throw new InvalidDataException(text[i]);
                    flips.Add(Number(w[1]), Tuple.Create(Number(w[2]), Number(w[3]), w[4]));
                    break;
                case "erase_cut": eraseCuts.Add(Number(w[1])); break;
                case "late_cut": lateCuts.Add(Tuple.Create(Number(w[1]), Number(w[2]), Number(w[3]))); break;
                case "prog_fail": progFail = Number(w[1]); break;
                case "erase_fail": eraseFail = Number(w[1]); break;
                case "cut_after": cutAfter.Add(Number(w[1])); break;
                case "prog_cut": progCuts.Add(new KeyValuePair<int, int>(Number(w[1]), Number(w[2]))); break;
                default: throw new InvalidDataException("unknown line: " + text[i]);
                }
            }
            if((level != 1 && level != 2) || script.Count == 0)
            {
                throw new InvalidDataException("a level 1 or 2 plan with requests is needed");
            }
            foreach(var s in factoryBad)
            {
                array[s * PagesPerSector][MarkAt] = 0;
            }
        }

        private static int Number(string s)
        {
            return int.Parse(s, NumberStyles.None, CultureInfo.InvariantCulture);
        }

        private static StreamWriter NewWriter(string path)
        {
            return new StreamWriter(path, false, new UTF8Encoding(false)) { AutoFlush = true };
        }

        private LimitTimer NewTimer(string name, WorkMode mode)
        {
            var created = new LimitTimer(machine.ClockSource, 1000000, this, name, 1,
                Direction.Ascending, false, mode, true, true, 1);
            created.Enabled = false;
            return created;
        }

        private static void Start(LimitTimer timer, long us)
        {
            timer.Enabled = false;
            timer.Limit = (ulong)us;
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void Schedule(Next what, long us)
        {
            loopNext = what;
            Start(loopTimer, us);
        }

        private void Write(string line)
        {
            if(log == null || finished) return;
            log.Write(line);
            log.Write('\n');
        }

        public void Trace(long t, string what)
        {
            if(trace == null || finished) return;
            var p = Process.GetCurrentProcess();
            trace.Write(t + " " + what + " host_ms=" + host.ElapsedMilliseconds + " cpu_ms=" +
                        (long)p.TotalProcessorTime.TotalMilliseconds + "\n");
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        // Sub-quantum virtual time: SyncTime advances the clock to the executed cycles.
        public long Sync()
        {
            if(cpu != null && !cpu.IsHalted) syncTime?.Invoke(cpu, null);
            return Now();
        }

        private class Operation
        {
            public bool Erase, Mark, Junk, Fail;
            public int Page, Cut;
            public byte[] Data;
        }

        private readonly IMachine machine;
        private readonly LimitTimer busyTimer, loopTimer, stampTimer;
        private readonly byte[][] array = new byte[Pages][];
        private readonly Decoded[] decoded = new Decoded[Pages];
        private readonly HashSet<int> factoryBad = new HashSet<int>();
        private readonly List<Tuple<char, int>> script = new List<Tuple<char, int>>();
        private readonly Dictionary<int, Tuple<int, int, string>> flips = new Dictionary<int, Tuple<int, int, string>>();
        private readonly HashSet<int> failed = new HashSet<int>();    // sectors gone bad
        private readonly List<int> eraseCuts = new List<int>();
        private readonly List<Tuple<int, int, int>> lateCuts = new List<Tuple<int, int, int>>();
        private readonly HashSet<int> cutAfter = new HashSet<int>();
        private readonly List<KeyValuePair<int, int>> progCuts = new List<KeyValuePair<int, int>>();
        private readonly byte[] dataIn = new byte[DataLen], dataOut = new byte[DataLen];
        private readonly Stopwatch host = Stopwatch.StartNew();
        private StreamWriter log, chipLog, trace;
        private ICPU cpu;
        private MethodInfo syncTime;
        private Random rng;
        private Operation pending;
        private string planPath;
        private int level, seed, programs, number, at, sweepAt, lpn, silent;
        private int erases, progFail, eraseFail, countdown, countdownBytes, guard = -1, quietFrom = -Quiet;
        private bool countdownSet, lost;
        private long stamps;
        private uint status;
        private Next loopNext;
        private bool wel, fail, dead, ready, open, isWrite, sweeping, finalSwept, finishing, finished;
    }

    // CN128's pins: SPI mode 0, a frame is CS low to CS high, a command takes effect at CS high.
    public class CN128 : ISPIPeripheral, IGPIOReceiver
    {
        private const int CmdId = 0x9F, CmdStatus = 0x05, CmdWriteEnable = 0x06, CmdRead = 0x03,
            CmdProgram = 0x02, CmdErase = 0x20;
        private static readonly byte[] Id = { 0x4E, 0x12, 0x10 };

        public CN128(IMachine machine)
        {
            this.machine = machine;
        }

        public void Reset()
        {
            inFrame = false;
            count = 0;
        }

        public void OnGPIO(int number, bool value)
        {
            if(number != 0) return;
            if(!value)
            {
                inFrame = true;
                count = 0;
                ignored = false;
                address = 0;
                sawReady = false;
                return;
            }
            if(!inFrame) return;
            inFrame = false;
            if(count == 0 || Bench == null || Bench.Dead) return;
            End();
        }

        public byte Transmit(byte data)
        {
            var bench = Bench;
            if(!inFrame || bench == null || bench.Dead)
            {
                // a chip that is not selected or has no supply: nothing but "busy" comes back
                return bench != null && bench.Dead ? (byte)0x01 : (byte)0xFF;
            }
            var n = count++;
            if(n == 0)
            {
                command = data;
                if(bench.Busy && command != CmdStatus)
                {
                    bench.ChipNote("IGNORED command=0x" + command.ToString("x2") + " reason=busy");
                    ignored = true;
                }
                if(command == CmdRead && !ignored) bench.Trace(bench.Sync(), "READ_FRAME");
                return 0xFF;
            }
            if(ignored) return 0xFF;
            switch(command)
            {
            case CmdId:
                return n <= Id.Length ? Id[n - 1] : (byte)0xFF;
            case CmdStatus:
                var status = (byte)((bench.Busy ? 1 : 0) | (bench.WriteEnabled ? 2 : 0) | (bench.Failed ? 4 : 0));
                if((status & 1) == 0 && waiting && !sawReady)
                {
                    sawReady = true;
                    waiting = false;
                    bench.Trace(bench.Sync(), "SEEN_READY");
                }
                return status;
            case CmdRead:
                if(n <= 3)
                {
                    address = address << 8 | data;
                    return 0xFF;
                }
                return bench.ReadByte(address + n - 4);
            case CmdProgram:
                if(n <= 3) address = address << 8 | data;
                else if(n < 4 + CargoBench.PageSize) buffer[n - 4] = data;
                return 0xFF;
            case CmdErase:
                if(n <= 3) address = address << 8 | data;
                return 0xFF;
            default:
                return 0xFF;
            }
        }

        public void FinishTransmission()
        {
            // Zephyr's STM32 SPI driver does not call it; the CS pin ends a frame.
        }

        private void End()
        {
            var bench = Bench;
            if(ignored) return;
            switch(command)
            {
            case CmdId:
            case CmdStatus:
            case CmdRead:
                return;
            case CmdWriteEnable:
                if(count != 1) Note("length=" + count);
                else bench.WriteEnable();
                return;
            case CmdProgram:
                var page = address / CargoBench.PageSize % CargoBench.Pages;
                if(count != 4 + CargoBench.PageSize || address % CargoBench.PageSize != 0)
                {
                    Note("length=" + count + " address=" + address);
                    return;
                }
                waiting = true;
                bench.Program(page, (byte[])buffer.Clone());
                return;
            case CmdErase:
                if(count != 4)
                {
                    Note("length=" + count);
                    return;
                }
                waiting = true;
                bench.Erase(address / CargoBench.PageSize % CargoBench.Pages / CargoBench.PagesPerSector);
                return;
            default:
                Note("unknown");
                return;
            }
        }

        private void Note(string why)
        {
            Bench.ChipNote("IGNORED command=0x" + command.ToString("x2") + " " + why);
        }

        private CargoBench Bench
        {
            get
            {
                if(bench == null) bench = machine.GetPeripheralsOfType<CargoBench>().FirstOrDefault();
                return bench;
            }
        }

        private readonly IMachine machine;
        private readonly byte[] buffer = new byte[CargoBench.PageSize];
        private CargoBench bench;
        private int command, count, address;
        private bool inFrame, ignored, sawReady, waiting;
    }
}
