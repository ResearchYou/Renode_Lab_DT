using System;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class Dump3 : IDoubleWordPeripheral, IKnownSize
    {
        public Dump3(IMachine machine)
        {
            foreach(var name in new[] { "Antmicro.Renode.Core.GPIO", "Antmicro.Renode.Core.Wire", "Antmicro.Renode.Core.Structure.SimpleContainer`1", "Antmicro.Renode.Peripherals.Timers.LimitTimer" })
            {
                Type t = null;
                foreach(var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    t = asm.GetType(name);
                    if(t != null) break;
                }
                Console.WriteLine("DUMP3 TYPE " + name + " => " + (t == null ? "NULL" : t.FullName));
                if(t == null) continue;
                foreach(var m in t.GetMembers(BindingFlags.Public | BindingFlags.Instance | BindingFlags.DeclaredOnly).OrderBy(m => m.Name))
                {
                    if(m is MethodInfo mi) Console.WriteLine("  M " + mi.ReturnType.Name + " " + mi.Name + "(" + string.Join(", ", mi.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")");
                    else if(m is PropertyInfo pi) Console.WriteLine("  P " + pi.PropertyType.Name + " " + pi.Name);
                    else if(m is FieldInfo fi) Console.WriteLine("  F " + fi.FieldType.Name + " " + fi.Name);
                    else if(m is EventInfo ei) Console.WriteLine("  E " + ei.EventHandlerType.Name + " " + ei.Name);
                }
            }
        }
        public long Size => 0x100;
        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
    }
}