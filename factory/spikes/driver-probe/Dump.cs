// Inspection helper: dumps the I2C/SPI-related types and members of the loaded Renode assemblies.
// Loaded with `include @/work/p/Dump.cs` and an object at 0x50000000.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class Dump : IDoubleWordPeripheral, IKnownSize
    {
        public Dump(IMachine machine)
        {
            this.Log(LogLevel.Info, "DUMP: start");
            foreach(var asm in AppDomain.CurrentDomain.GetAssemblies().OrderBy(a => a.GetName().Name))
            {
                Type[] types;
                try { types = asm.GetTypes(); }
                catch(Exception) { continue; }
                foreach(var t in types.OrderBy(t => t.FullName))
                {
                    if(!(t.Name.Contains("I2C") || t.Name.Contains("SPI") || t.Name.Contains("I2c") || t.Name.Contains("Spi")))
                    {
                        continue;
                    }
                    Console.WriteLine("DUMP TYPE " + t.FullName + " kind=" + (t.IsInterface ? "interface" : t.IsEnum ? "enum" : "class") + " base=" + (t.BaseType == null ? "-" : t.BaseType.FullName));
                    if(t.IsInterface || t.IsClass)
                    {
                        foreach(var m in t.GetMembers(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly).OrderBy(m => m.Name))
                        {
                            if(m is MethodInfo mi)
                            {
                                Console.WriteLine("  M " + (mi.IsAbstract || mi.IsVirtual ? "virt " : "") + mi.ReturnType.Name + " " + mi.Name + "(" + string.Join(", ", mi.GetParameters().Select(p => p.ParameterType.FullName + " " + p.Name)) + ")");
                            }
                            else if(m is PropertyInfo pi)
                            {
                                Console.WriteLine("  P " + pi.PropertyType.Name + " " + pi.Name);
                            }
                            else if(m is FieldInfo fi)
                            {
                                Console.WriteLine("  F " + fi.FieldType.Name + " " + fi.Name);
                            }
                        }
                    }
                }
            }
            Console.WriteLine("DUMP: done");
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
    }
}