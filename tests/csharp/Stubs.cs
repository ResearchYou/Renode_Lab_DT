// The few Renode types MockUSBHIDHost.cs uses, so it compiles and runs without Renode, and a
// driver: reads "R offset", "W offset value", "X" (machine reset) and "Q" lines on stdin.
using System;
using System.Globalization;
using System.IO;

namespace Antmicro.Renode.Core { public interface IStub { } }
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
}

public static class Driver
{
    public static int Main(string[] args)
    {
        Antmicro.Renode.Logging.LoggerExtensions.Out = new StreamWriter(args[1]);
        var host = new Antmicro.Renode.Peripherals.Miscellaneous.MockUSBHIDHost();
        host.LoadScript(args[0]);
        string line;
        while((line = Console.ReadLine()) != null && line != "Q")
        {
            var part = line.Split(' ');
            var answer = 0u;
            if(part[0] == "X") { host.Reset(); }
            if(part[0] == "R") { answer = host.ReadDoubleWord(long.Parse(part[1])); }
            if(part[0] == "W") { host.WriteDoubleWord(long.Parse(part[1]), uint.Parse(part[2])); }
            Console.WriteLine(answer.ToString(CultureInfo.InvariantCulture));
        }
        return 0;
    }
}
