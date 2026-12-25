// The few Renode types the peripherals use, so they compile and run without Renode, and two
// drivers that read one command per line on stdin.
//
//   host SCRIPT LOG     MockUSBHIDHost: "R offset", "W offset value", "X" (machine reset),
//                       "F" (the planned time is over), "Q"
//   bench SCRIPT LOG    PowerCutBench with its flash: "W address value", "X", "F", "Q"
using System;
using System.Globalization;
using System.IO;

namespace Antmicro.Renode.Time
{
    public struct TimeInterval { public double TotalMilliseconds { get { return 0; } } }
    public struct TimeStamp { public TimeInterval TimeElapsed { get { return new TimeInterval(); } } }
}
namespace Antmicro.Renode.Core
{
    public interface IMachine
    {
        Antmicro.Renode.Time.TimeStamp ElapsedVirtualTime { get; }
        void RequestReset();
    }
}
namespace Antmicro.Renode.Logging
{
    public enum LogLevel { Noisy, Debug, Info, Warning, Error }
    public static class LoggerExtensions
    {
        public static TextWriter Out;
        public static void Log(this Antmicro.Renode.Peripherals.IPeripheral p, LogLevel level,
            string message, params object[] args)
        {
            Out.WriteLine("00:00:00.0000 [INFO] mockUsb: " + string.Format(message, args));
            Out.Flush();
        }
    }
}
namespace Antmicro.Renode.Peripherals { public interface IPeripheral { void Reset(); } }
namespace Antmicro.Renode.Peripherals.Bus
{
    public interface IKnownSize { long Size { get; } }
    public interface IDoubleWordPeripheral : Antmicro.Renode.Peripherals.IPeripheral
    {
        uint ReadDoubleWord(long offset);
        void WriteDoubleWord(long offset, uint value);
    }
    public interface IWordPeripheral : Antmicro.Renode.Peripherals.IPeripheral
    {
        ushort ReadWord(long offset);
        void WriteWord(long offset, ushort value);
    }
    public interface IBytePeripheral : Antmicro.Renode.Peripherals.IPeripheral
    {
        byte ReadByte(long offset);
        void WriteByte(long offset, byte value);
    }
}

public class StubMachine : Antmicro.Renode.Core.IMachine
{
    public Antmicro.Renode.Time.TimeStamp ElapsedVirtualTime
    {
        get { return new Antmicro.Renode.Time.TimeStamp(); }
    }
    // The real one resets later; the driver does it when it reads "X".
    public void RequestReset() { }
}

public static class Driver
{
    public static int Main(string[] args)
    {
        if(args[0] == "bench") { Bench(args[1], args[2]); } else { Host(args[1], args[2]); }
        return 0;
    }

    private static void Host(string script, string log)
    {
        Antmicro.Renode.Logging.LoggerExtensions.Out = new StreamWriter(log);
        var host = new Antmicro.Renode.Peripherals.Miscellaneous.MockUSBHIDHost(new StubMachine());
        host.LoadScript(script);
        string line;
        while((line = Console.ReadLine()) != null && line != "Q")
        {
            var part = line.Split(' ');
            var answer = 0u;
            if(part[0] == "X") { host.Reset(); }
            if(part[0] == "F") { host.Finish(); }
            if(part[0] == "R") { answer = host.ReadDoubleWord(long.Parse(part[1])); }
            if(part[0] == "W") { host.WriteDoubleWord(long.Parse(part[1]), uint.Parse(part[2])); }
            Console.WriteLine(answer.ToString(CultureInfo.InvariantCulture));
        }
    }

    private static void Bench(string script, string log)
    {
        var bench = new Antmicro.Renode.Peripherals.Miscellaneous.PowerCutBench(new StubMachine());
        var nor = new Antmicro.Renode.Peripherals.Miscellaneous.NorSectors(bench);
        var control = new Antmicro.Renode.Peripherals.Miscellaneous.NorController(bench, nor);
        bench.LoadScript(script, log);
        string line;
        while((line = Console.ReadLine()) != null && line != "Q")
        {
            var part = line.Split(' ');
            if(part[0] == "X") { control.Reset(); nor.Reset(); bench.Reset(); continue; }
            if(part[0] == "F") { bench.Finish(); continue; }
            var address = long.Parse(part[1]);
            var value = uint.Parse(part[2]);
            if(address >= 0x50000000) { bench.WriteDoubleWord(address - 0x50000000, value); }
            else if(address >= 0x40023C00) { control.WriteDoubleWord(address - 0x40023C00, value); }
            else { nor.WriteDoubleWord(address - 0x08004000, value); }
        }
    }
}
