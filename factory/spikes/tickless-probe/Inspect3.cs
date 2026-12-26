// Third inspection helper: usart2 runtime type, UARTBase/IUART/UARTHub hierarchy, NVIC systick, bus hooks.
using System;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.UART;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class Inspect3 : IDoubleWordPeripheral, IKnownSize
    {
        public Inspect3(IMachine machine)
        {
            Console.WriteLine("INSPECT3: start");
            object u = null;
            try
            {
                var m = typeof(IMachine).GetMethods().First(x => x.Name == "TryGetByName" && x.GetParameters().Length == 2);
                var args = new object[] { "usart2", null };
                var ok = m.MakeGenericMethod(typeof(IPeripheral)).Invoke(machine, args);
                u = args[1];
                Console.WriteLine("usart2 ok=" + ok + " type=" + (u == null ? "null" : u.GetType().FullName));
                if(u != null) DumpType("usart2", u.GetType(), 6);
                args = new object[] { "nvic", null };
                ok = m.MakeGenericMethod(typeof(IPeripheral)).Invoke(machine, args);
                Console.WriteLine("nvic ok=" + ok + " type=" + (args[1] == null ? "null" : args[1].GetType().FullName));
            }
            catch(Exception e) { Console.WriteLine("usart2 err " + e); }
            DumpType("IUART", typeof(IUART), 5);
            DumpType("UARTBase", typeof(UARTBase), 4);
            DumpType("UARTHubBase", typeof(UARTHubBase<IUART, byte>), 4);
            DumpType("UARTHub", typeof(UARTHub<byte>), 3);
            var sb = machine.SystemBus;
            foreach(var name in new[] { "SetHookBeforePeripheralWrite", "SetHookAfterPeripheralRead", "AddWatchpointHook", "LogPeripheralAccess" })
            {
                foreach(var m in sb.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).Where(x => x.Name == name))
                    Console.WriteLine("BUSHOOK " + m.ToString() + " params=" + string.Join(" | ", m.GetParameters().Select(p => p.ParameterType.AssemblyQualifiedName + " " + p.Name)));
            }
            foreach(var tname in new[] { "Antmicro.Renode.Peripherals.Bus.BusHookDelegate", "Antmicro.Renode.Peripherals.Bus.Access", "Antmicro.Renode.Peripherals.Bus.SysbusAccessWidth" })
            {
                var t = AppDomain.CurrentDomain.GetAssemblies().Select(a => a.GetType(tname)).FirstOrDefault(x => x != null);
                if(t == null) { Console.WriteLine("TYPE " + tname + " not found"); continue; }
                Console.WriteLine("TYPE " + t.FullName + " kind=" + (t.IsEnum ? "enum" : t.IsInterface ? "interface" : "class") + " base=" + (t.BaseType == null ? "-" : t.BaseType.FullName));
                if(t.IsEnum) Console.WriteLine("  values: " + string.Join(", ", Enum.GetNames(t)));
                else if(typeof(Delegate).IsAssignableFrom(t))
                {
                    var inv = t.GetMethod("Invoke");
                    Console.WriteLine("  Invoke " + (inv == null ? "null" : inv.ReturnType.FullName + " (" + string.Join(", ", inv.GetParameters().Select(p => p.ParameterType.FullName + " " + p.Name)) + ")"));
                }
                else foreach(var m in t.GetMembers(BindingFlags.Public | BindingFlags.Instance).OrderBy(x => x.Name)) Console.WriteLine("  " + m);
            }
            // NVIC systick field object
            var cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
            if(cpu != null)
            {
                var nf = typeof(Antmicro.Renode.Peripherals.CPU.CortexM).GetField("nvic", BindingFlags.NonPublic | BindingFlags.Instance);
                var nvic = nf.GetValue(cpu);
                var sf = nvic.GetType().GetField("systick", BindingFlags.NonPublic | BindingFlags.Instance);
                var st = sf.GetValue(nvic);
                Console.WriteLine("systick container=" + (st == null ? "null" : st.GetType().FullName));
                if(st != null) DumpType("systickContainer", st.GetType(), 3);
                foreach(var f in nvic.GetType().GetFields(BindingFlags.NonPublic | BindingFlags.Instance).Where(f => f.Name.Contains("systick") || f.Name.Contains("exception")))
                    Console.WriteLine("NF " + f.FieldType.FullName + " " + f.Name);
            }
            Console.WriteLine("INSPECT3: done");
        }

        private static void DumpType(string label, Type t, int maxLevels)
        {
            const BindingFlags F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;
            int lvl = 0;
            for(var cur = t; cur != null && cur != typeof(object) && lvl < maxLevels; cur = cur.BaseType, lvl++)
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