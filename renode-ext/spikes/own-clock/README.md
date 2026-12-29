# Spike A: a clock for every machine

**Asked.** Why do timers of all machines but the last one tick at the edge of the quantum in Renode 1.16.1, can run-time C#
repair it, and does a multi-machine result then become independent of the quantum, the order of creation and the host's threads?

**Answer: yes, it worked.** The cause is a clock that all machines share. 25 lines give each machine its own. A medium that
decides at the synchronisation point (100 lines) then makes parallel runs byte-equal to serial ones. A second, smaller
defect accounts for almost all that is left of the quantum's influence.

The effect was measured before, in the factory's spike sa01 (`factory/spikes/quantum-tick-probe/README.md`), which ends
"Why Renode spares the last machine is not known". The explanation and the repair are new here.

Image `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1`
(`sha256:d20bbb79af01473394f1df9700eddb7744c0a7da65700225370cdf9f9af7f288`), board `stm32f4_disco`. No image was built.

| File | Content |
|---|---|
| `OwnClock.cs` | `emulation CreateMachineWithClock "n0"` in place of `mach create`; `machine SyncBeforeWrites sysbus.nvic` for the second defect |
| `SyncedUARTHub.cs` | `emulation CreateSyncedUARTHub "hub" 200` (latency in us, not below the quantum) |
| `node/`, `run.py OUT [prefix...]` | one machine looks at its own time: counter step, busy wait, one-shot timer, uptime |
| `chat/`, `net.py OUT [kind...]` | 2, 4 and 8 machines talk on a hub |

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p --cpu 4 --mem 6Gi \
  --collect /workspace/output --id rx-clock5 --out ~/lab-runs/rx/clock5 --cmd 'cd /work/p && python3 run.py /workspace/output/o'
```

## The cause

`mach create` calls `new Machine()` (`Extensions/UserInterface/Commands/MachCommand.cs:82,110,126`), whose
`createLocalTimeSource` is false (`Main/Core/Machine.cs:40,67-70`). `Emulation.TryAddMachine` then hands the machine the
emulation's `MasterTimeSource` (`Main/Core/Emulation.cs:160-167`). That source advances by the minimum over all its CPUs
(`Main/Time/TimeSourceBase.cs:617-639`, `HandlesCollection.cs:131-140`). Under serial execution it stands still until the last
machine runs, so all timers of the others jump at the end. `Machine(createLocalTimeSource: true)` is in the same source;
nothing in the monitor asks for it.

## One machine looks at its time (rx-clock5)

Two equal machines `a`, `b`, created in this order, 3 s virtual, serial. A right answer is `step 458`, `616`, `40559`.

| | Quantum | smallest counter step (ns) | 20 x 30 us busy wait (us) | 40 us one-shot (ns) |
|---|---|---|---|---|
| stock, `a` | 100 us | 100000 | 2000 | 100000 |
| stock, `a` | 1 ms | 11 (then 1000017) | 20000 | 1000000 |
| stock, `a` | 2 ms | 11 (then 2000017) | 40000 | 2000000 |
| stock, `b` | any of these | 458 | 616 | 40559 |
| own clock, `a` and `b` | any of these | 458 | 616 | 40559 |

Own clock: log hash `4c481cba` for both machines at 100 us, 1 ms and 2 ms, alone, in reversed order and in four parallel
runs. At 10 us it is `e4119049`. Stock: the fault moves to the other machine when the order is reversed.

## Machines that talk (rx-net2; the synced rows repeated in rx-net3)

`data` is the hash of the payload in order of arrival, `all` the hash of every log byte.

| | serial against 4 parallel runs | reversed creation | wall time, 8 machines, serial / parallel (4 CPU) |
|---|---|---|---|
| stock | 4 and 8 machines: `data` different in every run | `data` differs | 20.8 / 14.7 s |
| own clock, stock hub | `data` equal, `all` different in every run (8 machines) | `data` equal | 24.4 / 13.6 s |
| own clock, synced hub | **`all` equal**: `473bd2a0`, `e35859c4`, `bc405ecb` for 2, 4, 8 machines | **`all` equal** | 30.9 / 17.1 s |

So the own clock alone is not enough: with the stock hub, 8 machines in parallel at 200 us gave another `data` as well. The medium
has to decide while everybody stands still. The price is time: serial runs take half as long again with 8 machines. A parallel run
with the synced hub beats today's serial run only at 8 machines (17.1 against 20.8 s); at 4 it is even (8.5 against 8.3 s).

## Second defect

A write to the SysTick registers does not bring the clock up to the running instruction (`Cores/Arm-M/NVIC.cs`: `SyncTime`
only at `:714`, on a read of the counter). A timer started inside a quantum therefore counts from the last time report, and how
far that lies back depends on the quantum. `machine SyncBeforeWrites sysbus.nvic` hooks a `SyncTime` before every write.

| CAN experiment `set`, node clock minus bus time (n0) | 20 us | 100 us | 300 us |
|---|---|---|---|
| without the hook (rx-can12, rx-can13) | -261 us | -201 us | -101 us |
| with the hook (rx-can14) | -273 us | -273 us | -273 us |

All 105 bus frames shift by 60 to 100 us between quanta without the hook, and by at most 0.34 us with it. The single-machine log is
`9684cddd` at every quantum from 10 us to 2 ms with the hook (`exact-*` in rx-clock5). What remains: in `net.py`
the hash over all arrival times still changes with the quantum (rx-net3), though payload and the first 12 arrival times do not.
The cause of that rest was not looked for; the 0.34 us suggest the moment inside a block at which an interrupt is taken.

## Found on the way

`STM32_Timer` raises `SR.UIF` only if `DIER.UIE` is set (`Timers/STM32_Timer.cs:77`, master `:85`). On the chip the flag
is raised always and UIE only passes it on. Firmware that polls the flag waits for ever:
`POLLED without UIE: UIF=0 after 1 ms, expected 1` (rx-clock5, all machines).

## What failed on the way

- rx-clock1: the local client was cut off by its own `timeout`; no result here.
- rx-clock3 and rx-clock4: the one-shot test polled UIF without UIE and only measured its own 5 ms limit. The other columns
  are valid. This is how the finding above came up.
- rx-net3, kind `exact`, 200 us quantum with 200 us latency: 1 to 3 late characters, because latency equals the quantum.

## Not checked

- Only Cortex-M4 on the STM32F4 platform. Snapshots (`Save`/`Load`), GDB, multi-core machines and `mach clear` with an own clock were not tried.
- CANHub, Switch, wireless medium, GPIO and USB connectors were not put on the same rule. Own clocks with them behave as "own clock, stock hub".
- Not built into Renode. Upstream the change would be the flag in `MachCommand` or `Emulation.TryAddMachine`, plus media.
