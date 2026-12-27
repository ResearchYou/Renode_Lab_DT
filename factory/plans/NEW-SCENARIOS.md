# New scenarios with a finished spec

One row per spec written in the night of 24 to 25 December 2026. `ROADMAP.md` takes the row over
when the first build task starts.

| Name | One line | State | Risks |
|---|---|---|---|
| TideMark ([tidemark/SPEC.md](tidemark/SPEC.md)), roadmap candidate "write a driver from a datasheet" | Harbour tide gauge: one STM32F4 reads an invented TM24 pressure and temperature sensor over SPI and prints calibrated readings on UART; the trusted side is the C# chip model (`ISPIPeripheral` + chip-select GPIO + INT line) that knows the true pressure and temperature and logs every frame, FIFO sample, interrupt edge and fault; the student writes the driver from the datasheet; integer compensation with 64-bit intermediates, PROM CRC, latch, FIFO watermark and faults | spec; host model `tm24.py` proves 32-bit intermediate mutant fails on 1000/1000 seeds, all pure mutants 1.000, all timed margins >= 31.7 %; SPI frame/IRQ timing not yet run in Renode (spike drv01 settled interfaces and cost) | first build step must measure Zephyr SPI1 frame shape, IRQ-to-drain latency and full 30 s determinism/wall/memory; SPI clock (1 MHz) not visible to the model; level 2 wall time about 39 s Renode from spike |
| GridSync ([gridsync/SPEC.md](gridsync/SPEC.md), roadmap row 12) | Three phasor units discipline drifting clocks to 1 us with a PTP profile: four-stamp exchange, PI servo, then outlier filter, holdover and best-master choice; a C# model owns time, so grading is exact | spec; clock model, IRQ, servo and the removal of other time sources proven in `s1-probe-3` | level 2 wall time (about 125 s, up to 180); level 1 may be too easy; standard citations not checked |
| CarpatSat ([carpatsat/SPEC.md](carpatsat/SPEC.md), roadmap row 6) | On-board computer of a CubeSat on CAN: CCSDS packets, authenticated commands with a replay window, mode logic, then energy planning over two orbits, power cuts and latch-up | spec; MRAM over power cuts proven in `s1-probe-4` | CAN after a machine reset is unproven (first spike); level 2 wall time 150 to 175 s; planner window 2 to 3 points of charge |
| GaraVoce ([garavoce/SPEC.md](garavoce/SPEC.md)), roadmap row 11 | Station loudspeaker cabinet: q15 FIR, precise low-frequency notches, a click-free gain and clock-loss recovery on a double buffer with an 8 ms deadline; one STM32F4 | spec, feasibility spike done (`s2-probe-1`, `s2-probe-5`) | level 1 (about 92 lines) may be too easy; file input and clock loss of the codec model not yet run |
| PinVault ([pinvault/SPEC.md](pinvault/SPEC.md)), roadmap row 16 without BLE pairing | Drugs-cabinet lock: constant-time PIN check, count before answer, lock-out that survives a battery pull, journal, tamper, atomic PIN change; one nRF52840 | spec, core of the spike done (`s2-probe-3`, `s2-probe-4b`) | erase and torn erase of the store model, duration in virtual time at 64 MIPS on the nRF52840 |
| UndaVerde ([undaverde/SPEC.md](undaverde/SPEC.md)), roadmap row 10 | Four signal controllers along one boulevard: safe phase sequencing and width-derived pedestrian phases, then RS-485 corridor SYNC with bounded clock slew, a green wave judged from lamp edges, plan change, emergency preemption, centre silence, CRC/address filtering and fail-safe flash; four STM32F4 nodes, one trusted C# signal-head model each, a trusted centre; run on the 10x bench clock | spec; host model `corridor.py` proves all timed margins >=25 % on two seed bases (1000 seeds each), 16+16 mutants and 3 accepted alternatives | level 2 wall time for five Renode machines (est. 140-200 s); GPIO write latency, boot time and control-loop timing assumed until step 1 measures them; lamp-fault mutants caught on ~50 % of seeds by design |
| TimeCage ([timecage/SPEC.md](timecage/SPEC.md)), candidate C5 | Oven controller: deadline-monotonic scheduler from a table drawn at boot, response-time analysis, execution budgets that cut a runaway job, an emergency table and back, and at level 3 a step that never returns and must be cut from outside; work is counted as token steps against a C# model; one STM32F4 | spec, build step 1 done (tc02); host model `cage.py` on measured constants, three levels: every mutant caught on 1000 of 1000 seeds of two bases, accepted alternatives 100 %, smallest margin 25.7 % (level 2 deadline after a sleeping step) | no reference has flown; the cost of a level 3 cut inside a four-job run is unmeasured; the level 2 deadline margin is near 25 % |
| Tickless, working name ([tickless/SPEC.md](tickless/SPEC.md)), candidate C1; name proposals: **LampOwl** (the meter on the lamp post that opens an eye only when something happens) or **QuietTick** (the firmware that stops its own tick to live on one battery) | Gas-meter logger on a lamp post: count pulses, read a temperature on a published period, answer a concentrator only when asked, and do nothing otherwise; level 2 a battery budget (tickless, cost per pulse, period change); a C# peer logs bytes, edges, register accesses and the CPU's instruction count; one STM32F4 | spec; host model `meter.py`: 18 and 31 mutant rows caught on 1000 of 1000 seeds of two bases, accepted alternatives 100 %, smallest margin 45 % (level 2 idle rate); nothing flown | the idle limits rest on assumed costs (first build step: one tickless timer expiry); level 2 may be nearly free for a good level 1 design; the instruction count stands in for current |

## Candidates of lane S1 that were not chosen

- **Elevator group control.** The interesting part, dispatching, is graded by a mean waiting time,
  which depends on random passengers: a limit with a known failure rate needs many runs or a
  long one. The rest (door interlock, overload, fire mode) is safety logic, which PressGuard
  already teaches with a stronger standard behind it.
- **Traffic corridor.** The green wave is a table of offsets computed once; the firmware skill left is
  a serial protocol (AquaLine) and a conflict monitor (PressGuard). Its quality measure, vehicle delay,
  has the elevator's problem: it depends on a flow model nobody can check against reality.

## Candidates of lane S2 that were not chosen

- **BLE greenhouse.** Time slots and missed-slot recovery are QuakeNet's subject, and the energy
  budget would rest on radio states Renode does not account for.
- **Ethernet Modbus TCP gateway.** Ethernet with Zephyr is unproven here; the RTU half repeats
  AquaLine. First to probe if a networking scenario is wanted.
- **BLE pairing inside the smart lock.** Cut from PinVault; the reason is in its section 9.
