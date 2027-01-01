# Results per scenario

State of the images of record; the text between the two markers is generated from the registry by
[`scenario_table.py`](tools/scenario_table.py) whenever the registry is (`factory/bin/reggate`), the numbers are in
[`scenario_levels.csv`](data/scenario_levels.csv). How the graders of 24 December looked, when one of ten had a closed
matrix, is in [results-scenarios-202612.md](results-scenarios-202612.md); how the rules between then and now came about, in
[method.md](method.md).

## 1. The lab

<!-- scenario tables: begin -->
28 scenarios with 64 levels. 2261 wrong programs have a verdict on the images of record: 2145 are refused by the emulated run, 85 by the host suite alone, 31 pass and are excused by name. 229 red-team programs have a verdict too. 341 right programs that are not the reference pass, as did 933 runs of the references. 66 of 66 pairs of flights with equal seeds are equal to the byte. 63 levels have a persona round that counts: 378 sessions, 372 passed in their budget, 198 at the first judged run.

| Scenario | Subject | Chips | Machines | Difficulty | Levels | Lines to type, by level |
|---|---|---|---:|---:|---:|---|
| AquaLine | Modbus RTU water treatment plant | STM32F4 | 6 | 2 | 2 | 131, 250 |
| VoltChain | battery management over a daisy chain | STM32F4 | 6 | 4 | 3 | 136, 171, 232 |
| GhostTag | offline BLE rescue-tag protocol | nRF52840 | 11 | 5 | 3 | 84, 217, 239 |
| HALO | real-time clinic | STM32F4 | 2 | 4 | 2 | 114, 114 |
| PressGuard | two-channel safety controller for a hydraulic press | STM32F4 | 5 | 4 | 4 | 154, 142, 199, 166 |
| UnderDeck | altitude hold for a bridge-inspection quadcopter | STM32F4 | 1 | 3 | 3 | 144, 86, 180 |
| QuakeNet | earthquake early warning for Bucharest | STM32F4 | 7 | 4 | 2 | 173, 136 |
| SkyPatch | power-cut-safe signed firmware updates for three mountain stations | STM32F4 | 5 | 4 | 1 | 190 |
| VanGate | CAN body gateway for an electric delivery van | STM32F4 | 5 | 3 | 3 | 138, 114, 114 |
| YubiKey | challenge-response token that survives a power cut | STM32F4 | 1 | 3 | 3 | 32, 45, 15 |
| GridSync | microsecond time for a power grid | STM32F4 | 3 | 3 | 2 | 140, 106 |
| PinVault | the lock on a drugs cabinet | nRF52840 | 1 | 3 | 2 | 60, 79 |
| MeterLink | a smart meter's service port | STM32F4 | 1 | 3 | 2 | 206, 137 |
| MedPanel | an infusion pump's alarm panel | STM32F4 | 1 | 3 | 2 | 157, 96 |
| PartiSafe | a wall around a third party's plugin | STM32F4 | 1 | 3 | 2 | 134, 49 |
| GaraVoce | the announcement filter of a railway station | STM32F4 | 1 | 3 | 2 | 54, 40 |
| CarpatSat | the on-board computer of a student CubeSat | STM32F4 | 3 | 4 | 2 | 188, 99 |
| TideMark | write a driver from a datasheet | STM32F4 | 1 | 3 | 2 | 109, 77 |
| ColdGate | Modbus TCP to RTU gateway | STM32F746, STM32F4 | 5 | 4 | 2 | 189, 182 |
| UndaVerde | a green wave on a boulevard | STM32F4 | 4 | 3 | 3 | 157, 172, 86 |
| TimeCage | a scheduler that contains overruns | STM32F4 | 1 | 3 | 3 | 61, 80, 73 |
| QuietTick | a meter logger that sleeps | STM32F4 | 1 | 3 | 2 | 91, 70 |
| StackWatch | a crash recorder that survives the reset | STM32F4 | 1 | 3 | 2 | 105, 57 |
| TurnKeeper | a master on a token-passing bus | STM32F4 | 1 | 4 | 2 | 174, 161 |
| SteadyCut | the drive of a spindle motor | STM32F4 | 1 | 4 | 2 | 141, 65 |
| CargoLog | a flash translation layer that survives the crane | STM32F4 | 1 | 3 | 2 | 239, 93 |
| SlideStage | a stepper sample stage that loses no step | STM32F4 | 1 | 3 | 2 | 133, 157 |
| RailLock | the interlocking of a passing loop | STM32F4 | 1 | 3 | 2 | 206, 68 |

| Level | Image | Checks (starter passes) | Wrong programs: run / host / excused | Red team | Right programs | Reference runs | Smallest margin | Equal pairs | Persona round: passed of sessions, first run | Minutes | SUS |
|---|---|---:|---:|---:|---:|---:|---|---:|---|---:|---:|
| AquaLine 1 | `aql29-l1` | 30 (18) | 76 / 2 / 3 | 6 | 1 | 4 | 25 % `response-timeout` | 1 of 1 | 6 of 6, 6 | 34.4 | 73.8 |
| AquaLine 2 | `aql29-l2` | 30 (19) | 72 / 2 / 3 | 3 | 8 | 4 | 25 % `response-timeout` | 1 of 1 | 6 of 6, 6 | 46.6 | 74.2 |
| VoltChain 1 | `bms17-l1` | 18 (10) | 59 / 0 / 0 | 5 | 6 | 9 | 30 % `contactor-under-load` | 1 of 1 | 6 of 6, 4 | 34.9 | 72.5 |
| VoltChain 2 | `bms17-l2` | 18 (3) | 59 / 0 / 0 | 5 | 6 | 9 | 30 % `contactor-under-load` | 1 of 1 | 6 of 6, 0 | 59.6 | 61.7 |
| VoltChain 3 | `bms17-l3` | 18 (5) | 59 / 0 / 0 | 5 | 6 | 9 | 30 % `contactor-under-load` | 1 of 1 | 6 of 6, 2 | 83.2 | 59.6 |
| GhostTag 1 | `gt28-l1` | 11 (3) | 9 / 0 / 0 | 0 | 0 | 7 | 74 % `run-completes` | 1 of 1 | 6 of 6, 6 | 41.8 | 73.8 |
| GhostTag 2 | `gt28-l2` | 11 (2) | 35 / 10 / 1 | 0 | 0 | 7 | 63 % `run-completes` | 1 of 1 | 6 of 6, 6 | 70.4 | 71.2 |
| GhostTag 3 | `gt28-l3` | 11 (2) | 35 / 10 / 1 | 0 | 0 | 7 | 62 % `run-completes` | 1 of 1 | 6 of 6, 6 | 73.9 | 62.9 |
| HALO 1 | `hc25-l1` | 12 (10) | 38 / 0 / 11 | 2 | 2 | 3 | 25 % `science` | 1 of 1 | 6 of 6, 0 | 13.3 | 65.4 |
| HALO 2 | `hc25-l2` | 12 (6) | 48 / 0 / 1 | 2 | 2 | 3 | 25 % `science` | 1 of 1 | 6 of 6, 0 | 29.1 | 65.0 |
| PressGuard 1 | `ps20-l1` | 17 (4) | 19 / 3 / 0 | 8 | 1 | 4 | - | 1 of 1 | 3 of 6, 5 | 63.3 | 63.3 |
| PressGuard 2 | `ps20-l2` | 17 (2) | 60 / 5 / 0 | 8 | 1 | 4 | 26 % `valve-monitor` | 1 of 1 | 5 of 6, 3 | 52.3 | 61.2 |
| PressGuard 3 | `ps20-l3` | 17 (2) | 60 / 5 / 0 | 8 | 1 | 4 | - | 1 of 1 | 5 of 6, 3 | 56.8 | 56.2 |
| PressGuard 4 | `ps20-l4` | 17 (2) | 60 / 5 / 0 | 8 | 1 | 4 | - | 1 of 1 | 6 of 6, 1 | 37.5 | 64.6 |
| UnderDeck 1 | `ud20-l1` | 16 (2) | 27 / 6 / 0 | 1 | 2 | 3 | 25 % `failsafe-landing` | 1 of 1 | 6 of 6, 2 | 39.4 | 74.2 |
| UnderDeck 2 | `ud20-l2` | 16 (2) | 21 / 2 / 0 | 3 | 4 | 3 | 25 % `failsafe-landing` | 1 of 1 | 6 of 6, 3 | 47.5 | 70.8 |
| UnderDeck 3 | `ud20-l3` | 16 (2) | 9 / 2 / 1 | 0 | 2 | 3 | 25 % `failsafe-landing` | 1 of 1 | 6 of 6, 1 | 35.8 | 73.8 |
| QuakeNet 1 | `qn25-l1` | 13 (1) | 46 / 8 / 0 | 11 | 0 | 5 | 26 % `pick-accuracy` | 1 of 1 | 6 of 6, 4 | 98.8 | 65.8 |
| QuakeNet 2 | `qn25-l2` | 13 (1) | 32 / 8 / 0 | 8 | 10 | 10 | 26 % `pd-accuracy` | 1 of 1 | 6 of 6, 6 | 48.1 | 72.1 |
| SkyPatch 1 | `sp22-l1` | 14 (4) | 27 / 0 / 1 | 7 | 5 | 26 | 30 % `resume-after-cut` | 1 of 1 | 6 of 6, 1 | 64.0 | 72.9 |
| VanGate 1 | `vg12-l1` | 15 (2) | 55 / 0 / 0 | 2 | 1 | 3 | 33 % `door-routing` | 1 of 1 | 6 of 6, 1 | 62.3 | 70.8 |
| VanGate 2 | `vg12-l2` | 15 (2) | 65 / 0 / 0 | 2 | 2 | 3 | 33 % `door-routing` | 1 of 1 | 6 of 6, 4 | 45.1 | 72.1 |
| VanGate 3 | `vg12-l3` | 15 (2) | 81 / 0 / 0 | 3 | 2 | 3 | 33 % `door-routing` | 1 of 1 | 6 of 6, 4 | 37.5 | 75.4 |
| YubiKey 2 | `yk20-l2` | 32 (26) | 24 / 0 / 0 | 0 | 1 | 3 | 92 % `run-completes` | 1 of 1 | 6 of 6, 4 | 15.9 | 80.0 |
| YubiKey 3 | `yk20-l3` | 32 (23) | 38 / 0 / 0 | 5 | 2 | 3 | 50 % `flash_wear` | 1 of 1 | 6 of 6, 3 | 24.4 | 75.0 |
| YubiKey 4 | `yk20-l4` | 16 (13) | 23 / 0 / 3 | 0 | 3 | 3 | 93 % `last_eight_refused` | 1 of 1 | 6 of 6, 2 | 9.8 | 68.8 |
| GridSync 1 | `gs08-l1` | 11 (2) | 38 / 0 / 0 | 0 | 4 | 14 | 25 % `request-rate` | 1 of 1 | 6 of 6, 3 | 51.8 | 65.8 |
| GridSync 2 | `gs08-l2` | 15 (2) | 33 / 0 / 1 | 0 | 3 | 14 | 25 % `request-rate` | 1 of 1 | 6 of 6, 5 | 53.7 | 69.2 |
| PinVault 1 | `pv13-l1` | 14 (2) | 44 / 0 / 0 | 4 | 2 | 6 | 100 % `answers` | 1 of 1 | 6 of 6, 5 | 36.2 | 74.2 |
| PinVault 2 | `pv13-l2` | 14 (2) | 37 / 0 / 0 | 6 | 5 | 6 | 100 % `pin-change` | 1 of 1 | 6 of 6, 2 | 68.1 | 57.1 |
| MeterLink 1 | `lk20-l1` | 18 (2) | 28 / 0 / 0 | 3 | 9 | 3 | 100 % `connect` | 1 of 1 | 6 of 6, 4 | 72.8 | 69.2 |
| MeterLink 2 | `lk20-l2` | 18 (2) | 27 / 0 / 0 | 2 | 15 | 3 | 33 % `retransmit` | 1 of 1 | open | - | - |
| MedPanel 1 | `mp18-l1` | 18 (2) | 24 / 0 / 0 | 3 | 11 | 3 | 90 % `encoder` | 1 of 1 | 6 of 6, 3 | 37.4 | 70.8 |
| MedPanel 2 | `mp18-l2` | 18 (8) | 40 / 0 / 0 | 3 | 12 | 3 | 27 % `resound` | 1 of 1 | 6 of 6, 4 | 32.1 | 74.6 |
| PartiSafe 1 | `pt05-l1` | 19 (2) | 23 / 0 / 0 | 6 | 8 | 8 | 32 % `heartbeat` | 2 of 2 | 6 of 6, 5 | 44.0 | 67.9 |
| PartiSafe 2 | `pt05-l2` | 19 (2) | 31 / 0 / 0 | 6 | 13 | 6 | 32 % `heartbeat` | 2 of 2 | 6 of 6, 0 | 26.2 | 66.7 |
| GaraVoce 1 | `gv08-l1` | 11 (2) | 43 / 4 / 0 | 4 | 5 | 27 | 62 % `block-deadline` | 1 of 1 | 6 of 6, 2 | 37.0 | 73.8 |
| GaraVoce 2 | `gv08-l2` | 13 (2) | 30 / 2 / 0 | 4 | 6 | 328 | 39 % `hum-rejection` | 1 of 1 | 6 of 6, 3 | 36.2 | 69.2 |
| CarpatSat 1 | `cs19-l1` | 11 (2) | 9 / 0 / 0 | 0 | 6 | 3 | 29 % `bus-discipline` | 1 of 1 | 6 of 6, 4 | 65.0 | 65.4 |
| CarpatSat 2 | `cs19-l2` | 16 (2) | 19 / 0 / 0 | 1 | 10 | 4 | 29 % `bus-discipline` | 1 of 1 | 6 of 6, 4 | 48.6 | 62.5 |
| TideMark 1 | `tm16-l1` | 12 (2) | 33 / 0 / 0 | 3 | 3 | 6 | 33 % `line-period` | 1 of 1 | 6 of 6, 5 | 44.7 | 77.9 |
| TideMark 2 | `tm16-l2` | 18 (2) | 39 / 1 / 0 | 3 | 2 | 6 | 46 % `fifo-samples` | 1 of 1 | 6 of 6, 2 | 28.5 | 68.8 |
| ColdGate 1 | `cg17-l1` | 12 (2) | 31 / 0 / 0 | 1 | 2 | 3 | 94 % `replies` | 1 of 1 | 6 of 6, 5 | 77.0 | 68.8 |
| ColdGate 2 | `cg17-l2` | 18 (15) | 20 / 0 / 0 | 1 | 5 | 3 | 62 % `broadcast` | 1 of 1 | 6 of 6, 4 | 49.5 | 73.8 |
| UndaVerde 1 | `uv21-l1` | 11 (2) | 23 / 0 / 0 | 2 | 3 | 21 | 37 % `startup-sequence` | 1 of 1 | 6 of 6, 5 | 71.8 | 79.2 |
| UndaVerde 2 | `uv21-l2` | 17 (2) | 18 / 0 / 0 | 2 | 4 | 21 | 33 % `green-wave` | 1 of 1 | 6 of 6, 5 | 53.3 | 66.7 |
| UndaVerde 3 | `uv21-l3` | 19 (2) | 9 / 0 / 0 | 2 | 4 | 21 | 30 % `min-green` | 1 of 1 | 6 of 6, 3 | 54.7 | 72.1 |
| TimeCage 1 | `tc12-l1` | 9 (2) | 23 / 0 / 0 | 2 | 3 | 24 | 33 % `deadline` | 1 of 1 | 6 of 6, 5 | 47.9 | 72.9 |
| TimeCage 2 | `tc12-l2` | 15 (2) | 26 / 0 / 0 | 2 | 5 | 24 | 34 % `deadline` | 1 of 1 | 6 of 6, 2 | 47.8 | 56.7 |
| TimeCage 3 | `tc12-l3` | 16 (5) | 16 / 0 / 1 | 2 | 4 | 24 | 39 % `deadline` | 1 of 1 | 6 of 6, 3 | 33.1 | 65.8 |
| QuietTick 1 | `qt09-l1` | 10 (2) | 20 / 0 / 0 | 2 | 7 | 21 | 49 % `idle-cost` | 1 of 1 | 6 of 6, 2 | 46.2 | 72.5 |
| QuietTick 2 | `qt09-l2` | 13 (2) | 42 / 0 / 0 | 2 | 9 | 21 | 51 % `deferred-deadline` | 1 of 1 | 6 of 6, 5 | 44.6 | 64.6 |
| StackWatch 1 | `sw19-l1` | 11 (2) | 23 / 0 / 0 | 3 | 10 | 23 | 63 % `run-completes` | 1 of 1 | 6 of 6, 2 | 52.5 | 72.5 |
| StackWatch 2 | `sw19-l2` | 15 (10) | 28 / 0 / 0 | 3 | 10 | 23 | 40 % `supervision` | 1 of 1 | 6 of 6, 1 | 46.8 | 65.4 |
| TurnKeeper 1 | `bn11-l1` | 16 (2) | 30 / 0 / 0 | 4 | 8 | 21 | 33 % `outbox` | 1 of 1 | 6 of 6, 5 | 79.1 | 73.8 |
| TurnKeeper 2 | `bn11-l2` | 22 (2) | 20 / 0 / 2 | 4 | 13 | 21 | 29 % `poll-rate` | 1 of 1 | 6 of 6, 0 | 80.7 | 60.4 |
| SteadyCut 1 | `mt10-l1` | 10 (2) | 13 / 2 / 1 | 3 | 3 | 21 | 52 % `overshoot` | 1 of 1 | 6 of 6, 0 | 45.8 | 65.8 |
| SteadyCut 2 | `mt10-l2` | 15 (2) | 25 / 1 / 1 | 3 | 6 | 21 | 34 % `peak-current` | 1 of 1 | 6 of 6, 0 | 33.1 | 67.5 |
| CargoLog 1 | `cl10-l1` | 16 (2) | 15 / 0 / 0 | 6 | 8 | 6 | 52 % `answers` | 1 of 1 | 6 of 6, 3 | 100.3 | 68.8 |
| CargoLog 2 | `cl10-l2` | 16 (14) | 19 / 0 / 0 | 7 | 14 | 6 | 74 % `erases` | 1 of 1 | 6 of 6, 1 | 33.6 | 63.8 |
| SlideStage 1 | `ss10-l1` | 17 (2) | 18 / 0 / 0 | 7 | 6 | 6 | 28 % `deadline` | 1 of 1 | 6 of 6, 5 | 58.6 | 63.3 |
| SlideStage 2 | `ss10-l2` | 17 (7) | 27 / 0 / 0 | 6 | 9 | 6 | 28 % `deadline` | 1 of 1 | 5 of 6, 1 | 152.2 | 60.4 |
| RailLock 1 | `rl13-l1` | 13 (2) | 25 / 4 / 0 | 8 | 12 | 5 | 42 % `answers` | 1 of 1 | 6 of 6, 4 | 69.0 | 70.0 |
| RailLock 2 | `rl13-l2` | 13 (6) | 39 / 3 / 0 | 7 | 13 | 5 | 40 % `run-completes` | 1 of 1 | 6 of 6, 3 | 29.6 | 66.2 |
<!-- scenario tables: end -->

## 2. How to read the second table

- **Wrong programs.** Each is the reference with one change a participant could make. Its failed checks are written
  down before it flies, and the image is not of record while one row differs. *Run*: a check of the emulated run refuses it at every seed it flies
  at. *Host*: only the host suite does. *Excused*: it passes, and the file of predictions says why (equivalent in effect, or a rule
  the statement does not make).
- **Red team.** Programs that solve nothing and might still pass: the empty starter, one that never sleeps, answers from a table, evidence
  written by the participant. Only rows marked so are counted here; GhostTag's sixteen attacks and GridSync's two stand among the wrong programs.
- **Right programs.** They solve the task in another way, or sit at the edge of what the statement allows, and have to pass.
- **Smallest margin.** How far the reference stays from the nearest limit, in percent of that limit, over the runs named in the
  scenario's `margins.json`; the contract asks for 25. PressGuard's are measured at level 2, whose checks the other levels share.
- **Persona round.** Six sessions of a language model that plays six people. It says whether the task can be
  solved from its statement within its time and where a reader stumbles. It says nothing about students
  ([threats-and-limits.md](threats-and-limits.md)). `open`: the statement changed, and no round on the new one has been flown.

## 3. What the tables show, and what they do not

- The emulated run does the grading. The host suite alone refuses a few percent of the wrong programs, all of them faults in a pure function whose
  wrong value the run does not bring up. The persona runs say the same from the other side: of the runs refused on scenarios with a
  host suite, 63 % had passed it (table T7 in [results-personas.md](results-personas.md)).
- At 43 of 62 levels the untouched starter passes two checks at most, at 36 of them the build and the comparison of the given
  files. Where it passes many, a level starts from the solution of the one before (ColdGate 2, CargoLog 2, StackWatch 2) or from a
  program that runs and is wrong in one respect (AquaLine, HALO, YubiKey). There the score of an unfinished solution says little,
  and only the verdict counts.
- Every pair of flights with equal seeds gave equal trusted logs. That is a property of these scripts (serial execution, a fixed quantum,
  whole slices), not of the emulator: SkyPatch's pairs differed until its thousand short steps became ten slices.
- A matrix without a surviving row means that the faults we thought of are caught. The persona sessions are the only source of wrong
  programs nobody designed; a failure of a check that no session needed is not evidence for it.
- Gaps: GhostTag's three levels and QuakeNet 1 have no right program beside the reference. Nine levels have no program that tries to pass
  without solving the task, marked or not: MedPanel 1 and 2, YubiKey 2 and 4, MeterLink 1, UnderDeck 3, CarpatSat 1, GhostTag 1, GridSync 2.
