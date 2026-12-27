using System;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class Dump4 : IDoubleWordPeripheral, IKnownSize
    {
        public Dump4(IMachine machine)
        {
            foreach(var name in new[] { "Antmicro.Renode.Peripherals.I2C.STM32F4_I2C", "Antmicro.Renode.Peripherals.I2C.STM32F7_I2C" })
            {
                Type t = null;
                foreach(var asm in AppDomain.CurrentDomain.GetAssemblies()) { t = asm.GetType(name); if(t != null) break; }
                Console.WriteLine("DUMP4 TYPE " + name + " => " + (t == null ? "NULL" : t.FullName));
                for(var cur = t; cur != null && cur != typeof(object); cur = cur.BaseType)
                {
                    Console.WriteLine("  BASE " + cur.FullName);
                    foreach(var m in cur.GetMembers(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly).OrderBy(m => m.Name))
                    {
                        if(m is MethodInfo mi) Console.WriteLine("    M " + (mi.IsPublic ? "pub " : "priv ") + mi.ReturnType.Name + " " + mi.Name + "(" + string.Join(", ", mi.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)) + ")");
                        else if(m is FieldInfo fi) Console.WriteLine("    F " + fi.FieldType.Name + " " + fi.Name);
                        else if(m is PropertyInfo pi) Console.WriteLine("    P " + pi.PropertyType.Name + " " + pi.Name);
                        else if(m is ConstructorInfo ci) Console.WriteLine("    C " + string.Join(", ", ci.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)));
                    }
                }
            }
        }
        public long Size => 0x100;
        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
    }
}