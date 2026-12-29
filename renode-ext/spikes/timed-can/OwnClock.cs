// A machine with its own clock.   include @OwnClock.cs
//
//   emulation CreateMachineWithClock "n0"      instead of   mach create "n0"
//   mach set "n0"
//
// Renode 1.16.1's `mach create` calls `new Machine()`, and Emulation.TryAddMachine then gives every such
// machine the emulation's MasterTimeSource as its local time source. All machines share one clock, and
// that clock is the minimum of what all CPUs have reported. Under serial execution it stands still until
// the last machine runs, so the timers of every other machine fire at the end of the quantum.
// Machine(createLocalTimeSource: true) exists in the same source and gives each machine a clock of its own.
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Extensions
{
    public static class OwnClockExtensions
    {
        public static void CreateMachineWithClock(this Emulation emulation, string name)
        {
            var machine = new Machine(createLocalTimeSource: true);
            ((TimeSourceBase)machine.LocalTimeSource).Quantum = emulation.MasterTimeSource.Quantum;
            emulation.AddMachine(machine, name);
        }

        // Second defect: writing a timer's control register does not bring the clock up to the running
        // instruction, so a timer started in the middle of a quantum is counted from the last report.
        // This hook does what the timer models would have to do: machine SyncBeforeWrites sysbus.nvic
        public static void SyncBeforeWrites(this IMachine machine, IBusPeripheral peripheral)
        {
            machine.SystemBus.SetHookBeforePeripheralWrite<uint>(peripheral, (value, offset) =>
            {
                if(machine.SystemBus.TryGetCurrentCPU(out var cpu))
                {
                    cpu.SyncTime();
                }
                return value;
            });
        }
    }
}
