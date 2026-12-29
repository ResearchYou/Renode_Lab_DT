// A UART hub whose result does not depend on the host's threads or on the order of machine creation.
//   include @SyncedUARTHub.cs      emulation CreateSyncedUARTHub "hub" 200      (latency in us)
//
// The stock UARTHub hands a character to the receiver's time source while that may be running in another
// thread, so it lands in this quantum or in the next. Here characters are only noted, with the sender's
// exact time. At the master's synchronisation point, when every machine stands still, they are sorted by
// (time, name of the sender) and put into each receiver's own clock at time + latency. That moment is in
// the future of every machine as long as the latency is not below the quantum; LateEvents counts misses.
using System;
using System.Collections.Generic;
using System.Linq;

using Antmicro.Renode.Core;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.UART
{
    public static class SyncedUARTHubExtensions
    {
        public static void CreateSyncedUARTHub(this Emulation emulation, string name, int latencyInMicroseconds)
        {
            emulation.ExternalsManager.AddExternal(new SyncedUARTHub(latencyInMicroseconds), name);
        }
    }

    public class SyncedUARTHub : IExternal, IConnectable<IUART>, IDisposable
    {
        public SyncedUARTHub(int latencyInMicroseconds)
        {
            latency = (ulong)latencyInMicroseconds * 1000;
            time = EmulationManager.Instance.CurrentEmulation.MasterTimeSource;
            time.SyncHook += OnSync;
        }

        public void Dispose()
        {
            time.SyncHook -= OnSync;
        }

        public void AttachTo(IUART uart)
        {
            var machine = uart.GetMachine();
            var station = new Station { Uart = uart, Machine = machine, Name = EmulationManager.Instance.CurrentEmulation[machine] };
            station.Handler = value =>
            {
                if(machine.SystemBus.TryGetCurrentCPU(out var cpu))
                {
                    cpu.SyncTime();
                }
                lock(pending)
                {
                    pending.Add(Tuple.Create(machine.ElapsedVirtualTime.TimeElapsed.Ticks, station, value));
                }
            };
            stations.Add(station);
            uart.CharReceived += station.Handler;
        }

        public void DetachFrom(IUART uart)
        {
            var station = stations.First(s => s.Uart == uart);
            uart.CharReceived -= station.Handler;
            stations.Remove(station);
        }

        public ulong LateEvents { get; private set; }

        private void OnSync(TimeInterval elapsed)
        {
            var now = elapsed.Ticks;
            foreach(var c in pending.OrderBy(c => c.Item1).ThenBy(c => c.Item2.Name, StringComparer.Ordinal))    // stable: one sender's order is kept
            {
                var due = c.Item1 + latency;
                if(due <= now)
                {
                    LateEvents++;
                    due = now + 1;
                }
                foreach(var s in stations.Where(s => s != c.Item2))
                {
                    s.Machine.ScheduleAction(TimeInterval.FromTicks(due - now), _ => s.Uart.WriteChar(c.Item3), "SyncedUARTHub");
                }
            }
            pending.Clear();
        }

        private readonly ulong latency;
        private readonly MasterTimeSource time;
        private readonly List<Station> stations = new List<Station>();
        private readonly List<Tuple<ulong, Station, byte>> pending = new List<Tuple<ulong, Station, byte>>();

        private class Station
        {
            public IUART Uart;
            public IMachine Machine;
            public string Name;
            public Action<byte> Handler;
        }
    }
}
