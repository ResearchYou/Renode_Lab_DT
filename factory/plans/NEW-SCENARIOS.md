# New scenarios with a finished spec

One row per spec written in the night of 24 to 25 December 2026. `ROADMAP.md` takes the row over
when the first build task starts.

| Name | One line | State | Risks |
|---|---|---|---|
| GridSync ([gridsync/SPEC.md](gridsync/SPEC.md), roadmap row 12) | Three phasor units discipline drifting clocks to 1 us with a PTP profile: four-stamp exchange, PI servo, then outlier filter, holdover and best-master choice; a C# model owns time, so grading is exact | spec; clock model, IRQ, servo and the removal of other time sources proven in `s1-probe-3` | level 2 wall time (about 125 s, up to 180); level 1 may be too easy; standard citations not checked |
| CarpatSat ([carpatsat/SPEC.md](carpatsat/SPEC.md), roadmap row 6) | On-board computer of a CubeSat on CAN: CCSDS packets, authenticated commands with a replay window, mode logic, then energy planning over two orbits, power cuts and latch-up | spec; MRAM over power cuts proven in `s1-probe-4` | CAN after a machine reset is unproven (first spike); level 2 wall time 150 to 175 s; planner window 2 to 3 points of charge |
| GaraVoce ([garavoce/SPEC.md](garavoce/SPEC.md)), roadmap row 11 | Station loudspeaker cabinet: q15 FIR, precise low-frequency notches, a click-free gain and clock-loss recovery on a double buffer with an 8 ms deadline; one STM32F4 | spec, feasibility spike done (`s2-probe-1`, `s2-probe-5`) | level 1 (about 92 lines) may be too easy; file input and clock loss of the codec model not yet run |
| PinVault ([pinvault/SPEC.md](pinvault/SPEC.md)), roadmap row 16 without BLE pairing | Drugs-cabinet lock: constant-time PIN check, count before answer, lock-out that survives a battery pull, journal, tamper, atomic PIN change; one nRF52840 | spec, core of the spike done (`s2-probe-3`, `s2-probe-4b`) | erase and torn erase of the store model, duration in virtual time at 64 MIPS on the nRF52840 |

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
