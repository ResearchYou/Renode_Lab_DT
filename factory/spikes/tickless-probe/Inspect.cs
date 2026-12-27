// Inspection helper for the tickless probe: dumps UART, SysTick and CPU members from the
// loaded Renode assemblies, and lists the machine's peripherals and their types.
using System;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class Inspect : IDoubleWordPeripheral, IKnownSize
    {
        public Inspect(IMachine machine)
        {
            Console.WriteLine("INSPECT: start");
            var keys = new[] { "UART", "Uart", "Char", "ByteReceiver", "Hub", "CortexM", "SysTick", "NVIC", "LimitTimer", "Connector" };
            foreach(var asm in AppDomain.CurrentDomain.GetAssemblies().OrderBy(a => a.GetName().Name))
            {
                Type[] types;
                try { types = asm.GetTypes(); }
                catch(Exception) { continue; }
                foreach(var t in types.OrderBy(t => t.FullName))
                {
                    if(!keys.Any(k => t.Name.Contains(k) || (t.FullName != null && t.FullName.Contains("Peripherals.UART")))) continue;
                    if(t.Name.Contains("<") || t.Name.StartsWith("Uart")) { }
                    Console.WriteLine("TYPE " + t.FullName + " kind=" + (t.IsInterface ? "interface" : t.IsEnum ? "enum" : "class") + " base=" + (t.BaseType == null ? "-" : t.BaseType.FullName));
                    if(t.IsInterface || t.IsClass)
                    {
                        foreach(var m in t.GetMembers(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly).OrderBy(m => m.Name))
                        {
                            if(m is MethodInfo mi)
                                Console.WriteLine("  M " + (mi.IsAbstract || mi.IsVirtual ? "virt " : "") + mi.ReturnType.Name + " " + mi.Name + "(" + string.Join(", ", mi.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")");
                            else if(m is PropertyInfo pi)
                                Console.WriteLine("  P " + pi.PropertyType.Name + " " + pi.Name);
                            else if(m is FieldInfo fi)
                                Console.WriteLine("  F " + fi.FieldType.Name + " " + fi.Name);
                            else if(m is EventInfo ei)
                                Console.WriteLine("  E " + ei.EventHandlerType.Name + " " + ei.Name);
                        }
                    }
                }
            }
            var cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
            Console.WriteLine("CPU type=" + (cpu == null ? "null" : cpu.GetType().FullName));
            if(cpu != null)
            {
                Console.WriteLine("CPU props: " + string.Join(", ", cpu.GetType().GetProperties(BindingFlags.Public | BindingFlags.Instance).Select(p => p.PropertyType.Name + " " + p.Name)));
                Console.WriteLine("CPU fields: " + string.Join(", ", cpu.GetType().GetFields(BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Instance).Select(f => f.FieldType.Name + " " + f.Name)));
            }
            Console.WriteLine("INSPECT: done");
        }
        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
    }
}