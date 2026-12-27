# sa01 prediction (written before the first run)

Basis: uv05's three documents, the TimeCage probe (one machine), and a first reading of the
scenario trees (generators and `prj.conf`). Nothing below was measured by sa01.

## Item 2

- **a. Which interrupts.** Every interrupt raised by a machine's own timer is late on a non-last
  machine, not the SysTick alone: I expect the cause in how Renode's time source hands a slave
  machine its interval, which a TIM2 alarm shares. A SysTick slower than the quantum (100 Hz at
  1 ms) keeps its uptime and is only late by up to one quantum; faster than the quantum it loses
  ticks. Uptime after 10 virtual s on a non-last machine at 1 ms: 10 s at 100 and 1000 Hz, 5 s at
  2000 Hz, 1 s at 10 000 Hz; Zephyr's tickless default loses little (it computes elapsed time from
  the counter at each interrupt). A 500 us hardware alarm: half the alarms at 1 ms. nRF52840 (RTC,
  TIMER): the same pattern, the RTC kernel clock keeping its value because it is a free counter.
- **b. Outside interrupts.** A GPIO edge driven by a model on a non-last machine reaches the CPU at
  the next quantum boundary; two edges inside one quantum give one interrupt (the EXTI pending bit).
  UART bytes are queued: late, none merged or lost.
- **c. Sleeping and polling.** A single long `k_sleep` ends at most one quantum late. Busy waits
  on the cycle counter are not proof against it: on Cortex-M `k_cycle_get_32` is built from the
  SysTick and the announced ticks, so with a lost tick it is as wrong as the uptime (at best it
  advances within a quantum). A loop on a free-running hardware timer sees true time.
- **d. Machines.** One machine alone is not affected. With two, the first is affected exactly as
  with four.
- **e. Settings.** Only the quantum (and serial execution being off, which makes it random)
  matters. `AdvanceImmediately`, the order of settings and the seed change nothing;
  `PerformanceInMips` and `MaximumBlockSize 1` do not remove it.
- **f.** Two pods give byte-equal logs with serial execution.
- **Default quantum** of this Renode: 100 us.

## Item 3, first reading

| Scenario | Machines (last created) | Quantum | Tick | First guess |
|---|---|---|---|---|
| ColdGate | gw, scada, panel, fridge, rack (rack) | 100 us | 2000 Hz, ticked | late by at most 100 us; the student's gateway is created first |
| HALO | n0 flight computer, n1 bus computer (n1, trusted) | 100 us | 2000 Hz | late by at most 100 us; student non-last |
| SkyPatch | n3, n4, n0..n2 (n2) | 500 us | 2000 Hz | late by at most 500 us (tick equals quantum) |
| VoltChain | n1..n5, n0 (n0, the student's BMU) | 100 us | 2000 Hz | peers late by at most 100 us; student privileged |
| GhostTag | 3 gateways, 6 tags, attackers | 10 us | 32768 Hz RTC, tickless | late by at most 10 us |
| VanGate | n0..n4 (n4); the student's gateway is n2 | 100 us | 2000 Hz | late by at most 100 us |
| QuakeNet | n7, then stations | none set (default) | 2000 Hz | late by at most the default |
| GridSync | one or more `pmu`, no hub | 500 us | 2000 Hz | late by at most 500 us, and a drawn SysTick rate makes the tick shorter than the quantum: the one I expect to be **touched most** |
| UnderDeck, PinVault, GaraVoce, YubiKey | one machine | - | - | untouched |

No reference firmware of a scenario of record should *lose* time: none has a tick faster than its
quantum, GridSync's drawn SysTick excepted if it has more than one machine in an emulation.
