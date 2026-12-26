// Second inspection helper: machine API, usart2 runtime type and members, NVIC/SysTick fields.
using System;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.UART;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class Inspect2 : IDoubleWordPeripheral, IKnownSize
    {
        public Inspect2(IMachine machine)
        {
            Console.WriteLine("INSPECT2: start");
            DumpType("IMachine", typeof(IMachine), true);
            DumpType("Machine", machine.GetType(), true);
            try
            {
                foreach(var m in machine.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).Where(m => m.Name.Contains("Peripheral") || m.Name.Contains("UART") || m.Name.Contains("ByName") || m.Name.Contains("Access") || m.Name.Contains("Connect")))
                    Console.WriteLine("MM " + m.ReturnType.Name + " " + m.Name + "(" + string.Join(", ", m.GetParameters().Select(p => p.ParameterType.Name)) + ")");
            }
            catch(Exception e) { Console.WriteLine("MM err " + e.Message); }
            try
            {
                var b = machine.SystemBus;
                DumpType("IBusController", b.GetType(), true);
                foreach(var m in b.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).Where(m => m.Name.Contains("Peripheral") || m.Name.Contains("ByName") || m.Name.Contains("UART") || m.Name.Contains("Get")))
                    Console.WriteLine("BM " + m.ReturnType.Name + " " + m.Name + "(" + string.Join(", ", m.GetParameters().Select(p => p.ParameterType.Name)) + ")");
                var uart = b.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).FirstOrDefault(m => m.Name == "GetPeripheralByName" || m.Name == "GetByName");
                if(uart != null)
                {
                    foreach(var name in new[] { "usart2", "usart1", "nvic", "cpu" })
                    {
                        try
                        {
                            object o = null;
                            foreach(var m in b.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).Where(m => (m.Name == "GetPeripheralByName" || m.Name == "GetByName") && m.GetParameters().Length == 1))
                            { try { o = m.Invoke(b, new object[] { name }); } catch(Exception) { } if(o != null) break; }
                            Console.WriteLine("BUS NAME " + name + " -> " + (o == null ? "null" : o.GetType().FullName));
                            if(o != null) DumpType(name, o.GetType(), false);
                        }
                        catch(Exception e) { Console.WriteLine("BUS NAME " + name + " err " + e.Message); }
                    }
                }
            }
            catch(Exception e) { Console.WriteLine("BUS err " + e.Message); }
            var cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
            if(cpu != null)
            {
                var nf = cpu.GetType().GetField("nvic", BindingFlags.NonPublic | BindingFlags.Instance);
                var nvic = nf == null ? null : nf.GetValue(cpu);
                Console.WriteLine("NVIC obj=" + (nvic == null ? "null" : nvic.GetType().FullName));
                if(nvic != null) DumpType("NVIC", nvic.GetType(), false);
                foreach(var f in cpu.GetType().GetFields(BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Instance))
                    if(f.Name.ToLower().Contains("systick") || f.FieldType.Name.ToLower().Contains("systick")) Console.WriteLine("CPU SYSTICK FIELD " + f.FieldType.Name + " " + f.Name);
            }
            Console.WriteLine("INSPECT2: done");
        }

        private static void DumpType(string label, Type t, bool methodsOnly)
        {
            const BindingFlags F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;
            for(var cur = t; cur != null && cur != typeof(object); cur = cur.BaseType)
            {
                Console.WriteLine("== " + label + " level " + cur.FullName);
                foreach(var m in cur.GetMembers(F).OrderBy(m => m.Name))
                {
                    if(m is MethodInfo mi && !mi.IsSpecialName)
                        Console.WriteLine("  M " + (mi.IsPublic ? "pub " : mi.IsFamily ? "prot " : "priv ") + (mi.IsVirtual ? "virt " : "") + mi.ReturnType.Name + " " + mi.Name + "(" + string.Join(", ", mi.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")");
                    else if(m is PropertyInfo pi)
                        Console.WriteLine("  P " + pi.PropertyType.Name + " " + pi.Name);
                    else if(m is FieldInfo fi)
                        Console.WriteLine("  F " + fi.FieldType.Name + " " + fi.Name);
                    else if(m is EventInfo ei)
                        Console.WriteLine("  E " + ei.EventHandlerType.Name + " " + ei.Name);
                    else if(m is ConstructorInfo ci)
                        Console.WriteLine("  C " + ci.Name + "(" + string.Join(", ", ci.GetParameters().Select(p => p.ParameterType.Name)) + ")");
                }
            }
        }
        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
    }
}