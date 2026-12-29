// Reads every register an SVD file lists on a machine that has not run any code, then writes ones
// and zeros to the read-write bits. `emulation AuditRegisters "machine" @list @out`
using System;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public static class SvdAuditExtensions
    {
        public static void AuditRegisters(this Emulation emulation, string machineName, string list, string output)
        {
            emulation.TryGetMachineByName(machineName, out var machine);
            var bus = machine.SystemBus;
            using(var w = new StreamWriter(output))
            {
                var lines = File.ReadAllLines(list);
                foreach(var pass in new[] { "R", "W" })
                {
                    for(var i = 0; i < lines.Length; i++)
                    {
                        var f = lines[i].Split(' ');
                        var address = ulong.Parse(f[2].Substring(2), NumberStyles.HexNumber);
                        var size = int.Parse(f[3]);
                        var what = bus.WhatPeripheralIsAt(address);
                        var kind = what == null ? "-" : what.GetType().Name;
                        var name = what == null ? "-" : (machine.TryGetLocalName(what, out var n) ? n : "?");
                        if(what == null || (pass == "R" && f[4] == "write-only") || (pass == "W" && f[4] != "read-write"))
                        {
                            if(pass == "R")
                            {
                                w.WriteLine("{0} {1} {2} {3} skip", i, pass, kind, name);
                            }
                            continue;
                        }
                        Logger.Log(LogLevel.Error, "AUDIT {0} {1}", pass, i);
                        try
                        {
                            if(pass == "R")
                            {
                                w.WriteLine("{0} R {1} {2} {3:X}", i, kind, name, Read(bus, address, size));
                            }
                            else
                            {
                                // only the bits the SVD calls read-write; reserved bits are left alone
                                var mask = uint.Parse(f[7].Substring(2), NumberStyles.HexNumber);
                                Write(bus, address, size, mask == 0 ? 0xFFFFFFFF : mask);
                                var ones = Read(bus, address, size);
                                Write(bus, address, size, 0);
                                var zeros = Read(bus, address, size);
                                w.WriteLine("{0} W {1} {2} {3:X} {4:X}", i, kind, name, ones, zeros);
                            }
                        }
                        catch(Exception e)
                        {
                            w.WriteLine("{0} {1} {2} {3} exception:{4}", i, pass, kind, name, e.GetType().Name);
                        }
                    }
                }
                Logger.Log(LogLevel.Error, "AUDIT END 0");
            }
        }

        private static uint Read(IBusController bus, ulong a, int size)
        {
            return size == 8 ? bus.ReadByte(a) : size == 16 ? bus.ReadWord(a) : bus.ReadDoubleWord(a);
        }

        private static void Write(IBusController bus, ulong a, int size, uint v)
        {
            if(size == 8) { bus.WriteByte(a, (byte)v); }
            else if(size == 16) { bus.WriteWord(a, (ushort)v); }
            else { bus.WriteDoubleWord(a, v); }
        }
    }
}
