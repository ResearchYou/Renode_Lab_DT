// The trusted front of the PinVault cabinet: keypad, bolt, battery and the non-volatile store. It is all
// the evidence of a run.
//
// It draws nothing: vault_plan.py wrote every entry and every power cut into the script file. The front
// in vault_twin.py is this file in Python: change both. The firmware reaches the model only through the
// registers below; the log is written here, in the simulator's process, and no register shows the script,
// the phase or the simulated time.
//
// A power cut: from the cut to the reset of the machine nothing the firmware writes counts (a few more
// instructions can still run), RAM is destroyed by the reset macro of the script, the store is kept.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Exceptions;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class VaultFront : IDoubleWordPeripheral, IKnownSize
    {
        public VaultFront(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "tick", TickUs, Direction.Ascending,
                false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTick;
            lidTimer = new LimitTimer(machine.ClockSource, 1000000, this, "lid", TickUs, Direction.Ascending,
                false, WorkMode.OneShot, true, true, 1);
            lidTimer.LimitReached += OnLid;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;

        // Set after LogPath. Reads the script and starts the clock.
        public string LogPath { get; set; }

        public string ScriptPath
        {
            get { return scriptPath; }
            set
            {
                scriptPath = value;
                foreach(var line in File.ReadAllLines(value))
                {
                    var w = line.Split(' ');
                    if(w[0] == "store")
                    {
                        pageWords = Number(w[2]);
                        nv = Enumerable.Repeat(0xFFFFFFFFu, Number(w[1]) * pageWords).ToArray();
                    }
                    else if(w[0] == "pin")
                    {
                        pins[Number(w[1])] = uint.Parse(w[2], NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                    }
                    else
                    {
                        script.Enqueue(w);
                    }
                }
                log = new StreamWriter(LogPath, false) { AutoFlush = true, NewLine = "\n" };
                log.WriteLine("START " + script.Count.ToString(CultureInfo.InvariantCulture));
                timer.Enabled = true;
            }
        }

        // The machine was reset: after a cut that is the battery coming back, otherwise the firmware's own doing.
        public void Reset()
        {
            IRQ.Set(false);
            if(log == null) { return; }
            if(off)
            {
                if(late > 0) { Log("LATE", late.ToString(CultureInfo.InvariantCulture)); }
                Log("POWER");
            }
            else
            {
                Log("RESET");
            }
            off = false;
            late = 0;
            waiting = false;
            lidMoved = false;
            opsLeft = 0;
            turnAt = -1;
            pageCut = false;
            cutAtUs = long.MaxValue;
            cutAtResult = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x00) { return 0x50564C54; }
            if(offset == 0x04)
            {
                var flag = (waiting ? 1u : 0u) | (lidMoved ? 2u : 0u);
                waiting = false;
                lidMoved = false;
                IRQ.Set(false);
                return flag;
            }
            if(offset == 0x08) { return slot; }
            if(offset == 0x0C) { return change; }
            if(offset >= 0x28 && offset < 0x40) { return newDigits[(offset - 0x28) / 4]; }
            if(offset == 0x48) { return lidOpen ? 1u : 0u; }
            if(offset >= 0x10 && offset < 0x28)
            {
                if(!readSeen && entry > 0 && !off)
                {
                    readSeen = true;
                    readInstr = Instructions();
                    SyncTime();
                    readNs = Ns();
                }
                return digits[(offset - 0x10) / 4];
            }
            if(offset == 0x5C) { return nvAddr < nv.Length ? nv[nvAddr] : 0xFFFFFFFFu; }
            if(offset >= 0x80 && offset < 0xC0) { return pins[(offset - 0x80) / 4]; }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(off)
            {
                late++;
                return;
            }
            switch(offset)
            {
            case 0x40:
                var instructions = Instructions();
                SyncTime();
                Log("RESULT", entry, value, readSeen ? (long)(instructions - readInstr) : -1, readSeen ? Ns() - readNs : -1);
                if(cutAtResult || pageCut && erased) { Cut("result"); }
                break;
            case 0x44:
                SyncTime();
                Log("BOLT", value & 1);
                break;
            case 0x50:
                nvAddr = value;
                break;
            case 0x54:
                if(nvAddr >= nv.Length) { break; }
                var torn = NvOperation(false);
                nv[nvAddr] &= torn ? value | 0xFFFF0000u : value;
                SyncTime();
                Log("NV " + nvAddr.ToString(CultureInfo.InvariantCulture) + " " + nv[nvAddr].ToString("x8", CultureInfo.InvariantCulture));
                if(torn) { Cut("program"); }
                break;
            case 0x58:
                if(value * (long)pageWords >= nv.Length) { break; }
                var half = NvOperation(true);
                erased = true;
                for(var i = 0; i < (half ? pageWords / 2 : pageWords); i++) { nv[value * pageWords + i] = 0xFFFFFFFFu; }
                SyncTime();
                Log("ERASE", value, half ? 1 : 0);
                if(half) { Cut("erase"); }
                break;
            }
        }

        private void OnTick()
        {
            ticks++;
            var now = ticks * TickUs;
            if(now >= cutAtUs) { Cut("window"); }
            while(script.Count > 0 && long.Parse(script.Peek()[0], CultureInfo.InvariantCulture) <= now)
            {
                var w = script.Dequeue();
                if(w[1] == "fresh")
                {
                    for(var i = 0; i < nv.Length; i++) { nv[i] = 0xFFFFFFFFu; }
                    Log("FRESH " + w[2]);
                    Cut("fresh");
                    cutEntry = 0;
                }
                else if(w[1] == "entry")
                {
                    // A level 2 line has a condition and its own number: `fill` is typed until the first cut of the phase,
                    // `after7` only when that cut fell on entry 7.
                    var number = w.Length > 6 ? Number(w[6]) : entry + 1;
                    if(w.Length > 5 && (w[5] == "fill" && cutEntry != 0
                        || w[5].StartsWith("after") && cutEntry != Number(w[5].Substring(5)))) { continue; }
                    entry = number;
                    slot = (uint)Number(w[2]);
                    for(var i = 0; i < 6; i++) { digits[i] = (uint)(w[3][i] - '0'); }
                    cutAtResult = w[4] == "result";
                    change = w.Length > 7 ? 1u : 0u;
                    for(var i = 0; i < 6; i++) { newDigits[i] = change == 1 ? (uint)(w[7][i] - '0') : 0; }
                    if(w[4] != "page") { pageCut = false; }
                    else if(!pageCut) { pageCut = true; erased = false; }
                    opsLeft = w[4].StartsWith("op") ? Number(w[4].Substring(2)) : 0;
                    var turn = w[4].StartsWith("turn");
                    if(!turn) { turnAt = -1; }
                    else if(turnAt < 0) { turnAt = Number(w[4].Substring(4)); turnCount = -1; }
                    cutAtUs = w[4] == "-" || turn || pageCut ? long.MaxValue : now + CutWindowUs;
                    readSeen = false;
                    waiting = true;
                    Log("ENTRY " + entry.ToString(CultureInfo.InvariantCulture) + " " + w[2] + " " + w[3]
                        + (change == 1 ? " " + w[7] : ""));
                    IRQ.Set(true);
                }
                else if(w[1] == "lid")
                {
                    // `lid fill 3000 2000 25000`: open for 3 ms, closed for 2, open for 25.
                    if(w[2] == "fill" && cutEntry != 0) { continue; }
                    foreach(var part in w.Skip(3)) { lidMoves.Enqueue(long.Parse(part, CultureInfo.InvariantCulture)); }
                    OnLid();
                }
                else if(w[1] == "pull")
                {
                    Cut("pull");
                }
                else if(w[1] == "end")
                {
                    Log("END");
                    timer.Enabled = false;
                    log.Close();
                    log = null;
                    off = true;
                    return;
                }
                else
                {
                    throw new RecoverableException("VaultFront: unknown script line " + string.Join(" ", w));
                }
            }
        }

        // The lid changes sides now, and again after the next time in the list. The lid needs no battery.
        private void OnLid()
        {
            lidTimer.Enabled = false;
            lidOpen = !lidOpen;
            Log("LID " + (lidOpen ? "1" : "0"));
            if(!off)
            {
                lidMoved = true;
                IRQ.Set(true);
            }
            if(lidMoves.Count == 0) { return; }
            lidTimer.Limit = (ulong)lidMoves.Dequeue();
            lidTimer.Value = 0;
            lidTimer.Enabled = true;
        }

        // Does the power go in the middle of this store operation? `op3`: the third after the entry; `turn3`: the third
        // after the next erase, `turn0` the erase itself, however many entries that takes.
        private bool NvOperation(bool erase)
        {
            if(turnAt >= 0 && (turnCount >= 0 || erase)) { return ++turnCount == turnAt; }
            return opsLeft > 0 && --opsLeft == 0;
        }

        private void Cut(string why)
        {
            Log("CUT " + why);
            if(cutEntry == 0) { cutEntry = entry; }
            off = true;
            cutAtUs = long.MaxValue;
            IRQ.Set(false);
            machine.RequestReset();
        }

        private void Log(string what, params long[] values)
        {
            // Firmware that writes without end must not fill the disk: the last line says so.
            if(log == null || lines > MaxLines && what != "END") { return; }
            if(++lines > MaxLines && what != "END") { what = "FLOOD"; values = new long[0]; }
            log.WriteLine(what.Split(' ')[0] + " " + Ns().ToString(CultureInfo.InvariantCulture)
                + (what.Contains(" ") ? what.Substring(what.IndexOf(' ')) : "")
                + string.Concat(values.Select(v => " " + v.ToString(CultureInfo.InvariantCulture))));
        }

        private void Log(string what, string value) { Log(what + " " + value, new long[0]); }

        private static int Number(string text) { return int.Parse(text, CultureInfo.InvariantCulture); }
        private long Ns() { return (long)Math.Round(machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds * 1e6); }

        private ICPU Cpu() { return cpu ?? (cpu = machine.SystemBus.GetCPUs().First()); }

        private ulong Instructions()
        {
            return Convert.ToUInt64(Cpu().GetType().GetProperty("ExecutedInstructions").GetValue(Cpu()));
        }

        // Inside a quantum the virtual clock stands still while the processor executes. By reflection:
        // the method is not part of ICPU.
        private void SyncTime() { Cpu().GetType().GetMethod("SyncTime", Type.EmptyTypes).Invoke(Cpu(), null); }

        private const long TickUs = 10000;
        private const long CutWindowUs = 900000;
        private const int MaxLines = 60000;

        private readonly IMachine machine;
        private readonly LimitTimer timer, lidTimer;
        private readonly Queue<long> lidMoves = new Queue<long>();
        private readonly Queue<string[]> script = new Queue<string[]>();
        private readonly uint[] pins = Enumerable.Repeat(0xFFFFFFFFu, 16).ToArray();
        private readonly uint[] digits = new uint[6], newDigits = new uint[6];
        private ICPU cpu;
        private StreamWriter log;
        private string scriptPath;
        private uint[] nv = new uint[0];
        private int pageWords, opsLeft, lines, late;
        private long ticks, readNs, cutAtUs = long.MaxValue;
        private uint slot, nvAddr, change;
        private int entry, cutEntry, turnCount, turnAt = -1;
        private ulong readInstr;
        private bool waiting, readSeen, cutAtResult, off, lidOpen, lidMoved, pageCut, erased;
    }
}
