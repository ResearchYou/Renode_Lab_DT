// Inspection helper: lists Renode types/members whose name mentions MPU or CortexM/STM32F4 CPU.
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
    public class DumpMpu : IDoubleWordPeripheral, IKnownSize
    {
        public DumpMpu(IMachine machine)
        {
            foreach(var asm in AppDomain.CurrentDomain.GetAssemblies().OrderBy(a => a.GetName().Name))
            {
                Type[] types;
                try { types = asm.GetTypes(); }
                catch(Exception) { continue; }
                foreach(var t in types.OrderBy(t => t.FullName))
                {
                    if(!(t.Name.IndexOf("MPU", StringComparison.OrdinalIgnoreCase) >= 0
                         || t.Name.IndexOf("Mmu", StringComparison.OrdinalIgnoreCase) >= 0
                         || t.Name == "CortexM" || t.Name.Contains("CortexM")
                         || t.Name == "TranslationCPU"))
                    {
                        continue;
                    }
                    Console.WriteLine("TYPE " + t.FullName + " base=" + (t.BaseType == null ? "-" : t.BaseType.FullName));
                    if(t.Name.IndexOf("MPU", StringComparison.OrdinalIgnoreCase) < 0 && t.Name != "CortexM") continue;
                    foreach(var m in t.GetMembers(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly).OrderBy(m => m.Name))
                    {
                        if(m is MethodInfo mi)
                            Console.WriteLine("  M " + mi.ReturnType.Name + " " + mi.Name + "(" + string.Join(", ", mi.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")");
                        else if(m is PropertyInfo pi)
                            Console.WriteLine("  P " + pi.PropertyType.Name + " " + pi.Name);
                        else if(m is FieldInfo fi)
                            Console.WriteLine("  F " + fi.FieldType.Name + " " + fi.Name);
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