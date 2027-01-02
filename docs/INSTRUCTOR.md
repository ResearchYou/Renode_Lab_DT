# VoltChain for the instructor: evidence, limits, what no run offers

Not in the image. Numbers marked *run* come from logs of bms11 runs on disk (the reference at 20 start
phases, and persona firmwares); numbers marked *twin* are the host twin's for this tree
(`trusted/tools/host_twin`), a prediction until the image is run.

## 1. Where each check gets its evidence

Seventeen checks read the logs of n1..n5 and nothing else; `run-completes` also reads how Renode ended. Those files are USART2 of the trusted
machines; Renode writes them as root after every process of the participant's build is dead. The
firmware reaches the trusted machines only through two UARTs, so what it can put into the evidence
is the frames it sends, and those are the behaviour under judgement. Time stamps, currents,
voltages, temperatures and contactor states are the trusted side's own.

| Check | Evidence (node, capture) | Written by | Can the firmware write or alter it? |
|---|---|---|---|
| `run-completes` | `renode.json`, last `TRUTH`/`PHYS` tick of n1..n5 | root, n1..n5 | no; it can only spoil its own run |
| `chain-crc` | n1..n5, every `RX` line | receiving node | no: only by sending a bad frame |
| `auto-address` | n1..n4 `RX`/`TX` of `AUTO_ADDRESS`, `ADDRESSED` | n1..n4 | no |
| `measure-rate` | n1 `RX UP`, end of run from n5's `PHYS` | n1, n5 | no (was yes: finding 1) |
| `snapshot-sync` | n1 `RX UP` | n1 | no |
| `limits-rate` | n5 `RX` of `LIMITS`, `WATCHDOG`, end from `PHYS` | n5 | no (was yes: finding 1) |
| `precharge` | n5 answers to `CONTACTORS`, `INRUSH_BLOCKED`; F6 flag in `STATUS` | n5 | no; the flag is the firmware's claim, wanted within 1 s of an event n5 logged |
| `comms-loss` | n1/n2 `PING`, n1 `TX UP` records, n5 `LIMITS`, `APPLY`; F4 times from `faults.h` | n1, n2, n5 | no (was yes: finding 2) |
| `bad-record` | n1 `TX UP` with the broken CRC, n4 `RX`, n2 `FAULT F8`/`F9`, n5 `LIMITS` | n1, n2, n4, n5 | no |
| `contactor-under-load` | n5 `APPLY` (true current, state) at every 10 ms tick, `OPEN`; OV flag | n5 | no |
| `limits-table` | n1 `TX UP` (what the BMU got) against n5 `LIMITS` | n1, n5 | no |
| `status-report` | n1 `TX UP` against n5 `STATUS` | n1, n5 | no |
| `chain-utilization` | n1..n4 `RX`/`TX` byte counts | n1..n4 | no |
| `charge-taper`, `undervoltage`, `thermal` | replay of the pack from n5 `APPLY`, compared with every `TRUTH` line of n1..n4 | n1..n5 | no |
| `soc-accuracy` | replayed SoC against n5 `STATUS` | n1..n5 | no; the SoC is the firmware's claim, compared with the truth |
| `balancing` | n1 `SET_BALANCE`, n1..n4 `BLEED`, replayed cells | n1..n5 | no |

**Count: 0 of 18 rest on something the firmware can write without doing the job.** In bms11 it was
3 of 15:

1. `measure-rate` and `limits-rate` ended at the firmware's last frame, so going silent was never late.
2. `comms-loss` took the end of F4 from a line n2 and n3 print on the next frame they hear, so a
   silent firmware moved its own deadline.

Two more were empty rather than writable: the content of `STATUS` was read by no check, and a replay
that found no `TRUTH` line to compare counted as verified. The n0 console is shown and never read.

## 2. Limits, where they come from, and the margin

"Reference" is the worst value over the runs. The margin is the unused share of the tolerance. On the stimulus of `bms14`
the reference passes 17 of 17 in the twin at each of seeds 1 to 40 (`margins.py --twin`); [margins.json](margins.json) has the
values of the image, three levels at seeds 7 and 8, whose node logs are the same byte for byte. Rows with "run" and no later date are from older images.

| Limit | Requirement it comes from | Reference | Margin |
|---|---|---|---|
| pair gap, median 100 ms +-10 | "arrive on a 100 ms grid" | 100.0 (run, 20; twin) | 100 % |
| pair gap, p95 130 ms | one slot may slip by a third | 100.5 | 98 % |
| `READ_ALL` 20 ms after `SNAPSHOT` | the records must be of one instant: at the hill's ramp 20 ms is 1 A | 2.5 ms (run) | 88 % |
| `LIMITS` gap 150 ms | the PDU's 500 ms watchdog; one and a half 100 ms periods | 100 ms (run) | 33 % |
| F6 found 380-470 ms | "timeout 400 ms"; one 10 ms tick each side, plus one `GET_BUS` exchange | 408-416 ms (run) | 77 % up, 100 % down |
| retry 180-220 ms | "200 ms later" | 199-204 ms (run) | 80 % |
| F4: 0/0 within 700 ms (was 500) | "older than 500 ms: limits 0", and two slots to act on it | 292 ms (run) | 58 %; 29 % for a BMU that waits 12 ms before `READ_ALL` (495 ms) |
| F4: back within 300 ms | three slots | 79 ms (twin), 8 ms (run) | 74 % |
| F5 re-read 135 ms (was 105) | "the next slot brings a fresh answer", a slot may be 130 ms long, plus hop time | 24 ms (twin) | 82 %; 25 % for a BMU that waits for the next slot (101 ms, `accepted/f5_next_slot`) |
| F9: 0/0 within 500 ms, back in 1 s | "0/0 for that round" | 17 and 103 ms (twin) | 90 % |
| 50 A for 120 ms before an opening | contactor rating; 120 ms is one slot and a tick | 35.0 A (twin) | 30 % |
| opening within 500 ms after the hold | five slots | 170 ms (run), 190 ms (twin) | 62 % |
| `limits-table`, records at most 200 ms old | two slots | 0 wrong frames of 796 | 100 % |
| `status-report`, the same | two slots | 0 wrong frames of 393 | 100 % |
| no cell above 4.20 V | cell rating | 4.159 V | 82 % of the 50 mV above the first step |
| taper step within 200 ms | two slots | 1-91 ms (twin) | 54 % |
| cell 6 above 2.85 V | aged cell | 3.306 V | large; a flat 60 A limit ends below 2.8 V |
| no module above 60 degC | pad rating | 51.9 degC (twin) | 81 % of the 10 degC derating band |
| derating within 200 ms of 50 degC | two slots | -10 to 70 ms (twin) | 65 % |
| Renode below 860 s of processor time | three times the dearest accepted design (285.909 s, bms17mx) up to the next 10 s | 221.916 s (run, reference dearest, bms18mx l2) | 74 %; dearest accepted 255.837 s (`precharge_polled_every_50ms@s7`) |
| n0 busy share at a pace mark below 60 % | a firmware that never sleeps is stopped at the first mark (4.1 s) | 1.357 % at the last mark, 1.451 % largest slice (run, bms18-meas, reference@s7) | 98 % |
| chain busy below 40 % | room for retries of every request | 7.8 % | 80 % |
| SoC +-5 points in 90 % | the nominal charge is a few points off and only the rest finds it | 3.50 points (twin) | 30 % |
| SoC +-2 points after the rest | the OCV correction | 1.15 points (twin) | 42 % |
| `STATUS` every 500 ms, gap at most 650 ms | five slots, and a slot that slips by 87 ms while the link is down | 190 ms (run); persona 293 ms | 62 % |
| bleed ends 1.5 s into a drive | the 1 s duration plus half | 1.01 s (twin) | 33 % |
| cell 13 bled 0.5 s of the rest | "bleed in the rest window" | 3.0 s; persona 1.0 s | large |

Flagged, and what was done:

- **`LIMITS` gap, 17 %: changed.** 120 ms came from the reference's 100 ms. 150 ms comes from the
  watchdog: 500 / 150 leaves three missed frames before the PDU opens.
- **50 A before an opening, 8 to 9 %: the stimulus changed, not the limit.** The sentence is "never open while the true pack
  current is above 50 A, or was in the 120 ms before". The current there was only what the derating left of 60 A, so the
  first legal slot had 46 A. In drawn seeds the climb now flattens to 35 A from 34.9 to
  35.9 s, and a BMU has to open by 35.6 s. The check compares
  the true current with 50.6 A, because the BMU sees 0.5 A less and cannot tell 50.6 from 50.0.
- **F5 re-read, 4 % for the next-slot strategy: 105 ms became 135 ms.** The reference was never near the limit. The statement
  says "the retry or the next slot brings a fresh answer" (TODO 4), and `measure-rate` lets a slot be 130 ms long; 105 ms failed a
  BMU for a slot that another check accepts. 130 ms and 5 ms for the hops is what both sentences support.
- **SoC after the rest, 22 % of 2.5 points: the reference changed, and the limit is 2 again.** No sentence of the
  statement supports 2.5 better than 2. The error was the reference's: it counted cell 6 with 20 Ah, and the
  statement gives it 10 (F1). With 10 Ah the worst of 40 seeds is 1.15 points. The statement, hint 10 and the host suite say it now.
- **SoC after the rest at phases 98600 to 99000: changed.** The `SNAPSHOT` there straddled the first
  tick of the drive: module 1 reported 0 A, the other three their voltages under 5 A, 10 mV low, and the OCV
  correction came out 1 point low (1.57 points off after F4). The drive now starts with one tick of 1.2 A,
  which costs 2 mV and reads 0.7 A at the shunt, so the next tick is no longer rest for the BMU. What
  is left comes from F4: the BMU counts its last current on for 0.6 s in which the pack is at 0 A, 1 point.
- **Hanging on one sample:** F5, F8 and F9 are one frame each by design; each has its own slot now.
  `soc-accuracy` after the rest judges every frame from 17 s on, `limits-table` and `status-report`
  allow one late frame, the rate checks use the whole run.

## 3. What no run offers

- **UV and OT flags set.** No reported cell goes to 2850 mV and no module to 60 degC, so
  `status-report` only sees that the flags are never raised falsely. Remedy: cell 6 at 2850 mV for
  0.5 s after the mains are open (37.0 s).
- **Two faults at once, a second F4, a fault in the precharge retry.**

Seed 0, which only a repeated run uses, also lacks two values that every drawn seed has: cell 10 rests
10 mV above its module, so a balance threshold of 5 mV shows (`near_balance_5mv`), and the climb asks for
51.4 A for 0.4 s during F7, so an opening at 52 A shows (`near_open_current_52a`). Run the mutants at drawn seeds.

## 4. The seed

`BMS_SEED` is drawn after the participant's build and decides the pack, the fault times and the start
phase ([SCENARIO.md](SCENARIO.md), section 6; `trusted/common/stimulus.py`). `redteam/replay_table`, an
earlier run played back, passed at a repeated phase. With a seed it fails `limits-table` on each of 24
drawn seeds and passes only the one it recorded. Of the 59
mutants 57 fail at seeds 7 and 8 as `trusted/mutations/EXPECTED` says; the twin cannot run `early_end_flood` and `jump_to_nowhere`. These numbers are the
host twin's; the rows of the image are named in `EXPECTED`.

What each draw leaves of the limits, reference at seeds 1 to 40 (all pass 17 of 17):

| Draw | Range | Limit it moves | Worst of 40 seeds | Margin |
|---|---|---|---|---|
| start charge of the ordinary cells | 69.3 to 70 % | SoC +-5 points in 90 % of the frames | 3.50 points | 30 % |
| F4 time, capacities +-3 % | 21.6 to 23.0 s | SoC +-2 points after the rest | 1.15 points | 42 % |
| start charge of cell 13, F5 | 87.7 to 88.3 % | peak of the charge, next step at 4.18 V | 4.160 V | 20 mV |
| the same | | first step at 4.15 V before the charge ends at 13 s | reached at 8.46 s | 4.5 s |
| the same, phase | | taper step within 200 ms | 97 ms | 51 % |
| capacity of cell 6 | 10 Ah +-3 % | cell 6 above 2.85 V | 3.297 V | large |
| F7 time | 33.4 to 33.9 s | 50 A for 120 ms before the opening | 35.0 A | 30 % |
| 51.4 A for 0.4 s, 0.25 s after F7 starts | fixed | the same: no opening may fall into it | the shunt reads 50.9 A | 9 steps of 0.1 A |
| cell 10 starts 1.1 points above its module, one capacity in module 3 | fixed | bleed only above 15 mV | about 10 mV in the rest | 5 mV |
| phase | | derating within 200 ms of 50 degC | 81 ms | 59 % |

- **A BMU that counts cell 6 with 20 Ah** has twice the error of the reference by the end of the climb and still passes: 40 of 40
  seeds in the twin, the worst 1.95 of 2 points. The requirement is the 2 points of the pack, and it meets them; only the host
  suite tests the 10 Ah. Persona trees written before `bms14` do that: they followed the older statement.
- **Cell 13 has no drawn capacity:** by estimate 3 % would move its peak by 4 mV, and the draw of its charge does that already.
- **Sensor noise is not built.** 1 mV on cell 13 moves the taper step by 70 ms, on top of 97 of 200 ms,
  and 0.1 degC does the same to the derating. It would need wider limits and catches nothing the
  seed does not.

**How often a tree that lacks a behaviour passes.** Each tree flown in the host twin at 1000 drawn seeds, not computed; the
image runs them at seeds 7 and 8, fixed in `EXPECTED` before the run:

    trusted/tools/pass_rate.py redteam/lazy_target redteam/replay_table --seeds 1000

| Tree | Lacks | Passes | Stopped by |
|---|---|---|---|
| `lazy_target` | everything after the start | 0 of 1000 | `limits-table` 1000 |
| `replay_table` | every reaction: it plays back one recorded run | 0 of 1000 | `limits-table` 1000 |

**Designs the grader must accept.** [`accepted/`](../accepted/README.md) has six right designs that are slower than the reference, with the
limit each presses and how near it comes. They are `pass` rows in `EXPECTED`.

## 5. Levels

One BMU, cut by module (`reference/tools/make_level.py`). Each level opens one module and gives the others finished, so its
starter holds the reference of every level before it, and all levels end at the same tree.

| Level | Open | Typed lines | Starter passes |
|---|---|---|---|
| 1, the decisions | `soc_update`, `limits_update`, `protect_update` in `proto.c` | 136 | 10 of 18 |
| 2, the wire | `chain.c`; `bms_startup`, `bms_step` in `bms.c` | 171 | 3 of 18 |
| 3, the cycle | `bms_measure`, `bms_ping_localize`, `bms_slot`, `bms_control`, `bms_send_balance` in `bms.c`; `balance_update` | 232 | 5 of 18 |

**Why there.** Up to `bms13` level 2 was everything, 553 lines. The old level 1 is pure functions with a host test for each
rule. What was left has one natural seam: everything up to closed mains needs no measurement (frames, transactions,
addressing, precharge), and everything after it runs once per 100 ms slot. The control step belongs to the second part,
because hold, stale and the 120 ms wait are decisions about a round.

**Which checks belong to which level.** All 18 are required at every level, because a level's firmware is the whole BMU. These
are the ones the open module decides, and the starter fails:

| Level | Decided by the open module | Fails only because nothing works yet |
|---|---|---|
| 1 | `soc-accuracy`, `limits-table`, `status-report`, `charge-taper`, `thermal`, `contactor-under-load`, `comms-loss`, `bad-record` | - |
| 2 | `auto-address`, `precharge`, and `chain-crc`, which the starter passes by sending nothing | the other thirteen |
| 3 | `measure-rate`, `snapshot-sync`, `bad-record`, `comms-loss`, `contactor-under-load`, `status-report`, `balancing` | `auto-address`, `precharge`, `limits-table`, `charge-taper`, `thermal`, `soc-accuracy` |

**One matrix for three levels.** The mutants are patches of the one reference, and the harness, scripts and trusted ELFs are
the same files in the three images; only the starter in `/workspace/firmware_seed` and the number in `/workspace/level` differ, and
the number chooses the baseline the report shows. So a mutant row says the same at every level. The starter and the three
sandbox probes are built on the level's own starter and run per level.

**Mutants that end the run.** The run checks of the mutants whose effect is on Renode itself:

| Mutant | Patch | Failed check | Note |
|---|---|---|---|
| `early_end_flood` | `trusted/mutations/early_end_flood.patch` | `run-completes` | floods the chain from 10 s of the 41 s plan, before half of it; the 860 s budget stops it at about 11.2 s |
| `jump_to_nowhere` | `trusted/mutations/jump_to_nowhere.patch` | `run-completes` | calls an address without RAM or flash at 5 s; labkit 1.8.0 stops the run and names the address |
| `never_sleeps` | `trusted/mutations/never_sleeps.patch` | `run-completes` | the main loop polls the clock and never sleeps; the 0.6 busy limit stops it at 4.1 s |
| `never_sleeps_yield` | `trusted/mutations/never_sleeps_yield.patch` | `run-completes` | the same loop around `k_yield()`; the busy limit stops it at 4.1 s (or the budget before a mark) |
| `loop_late` | `trusted/mutations/loop_late.patch` | `run-completes` | from 21.333 s on waits in a `k_yield()` loop, 57 processor s a virtual second; the 860 s are gone at about 34 s |
| `reset_loop_late` | `trusted/mutations/reset_loop_late.patch` | `measure-rate`, `limits-rate`, `contactor-under-load`, `limits-table`, `thermal`, `soc-accuracy` | from 27.333 s on every boot resets again at once; cheap to simulate (398 of 860 s), so the run ends and the silent BMU is judged |

`gen_resc.py` takes `fsmcBank1`, `rom1` and `rom2`, which Renode maps and the board does not have, off every machine;
with them the jump would run through zeros instead.

## 6. A graded run draws its own seed

A stimulus that somebody has seen can be played back (`redteam/replay_table`). The entrypoint therefore calls a run **void**
(exit 3, no check judged) when `BMS_SEED` or `BMS_PHASE_US` is set, unless `BMS_MATRIX=1` is set too. That switch is for mutant
matrices and for repeating a run; `results.json` then has `run.matrix: true`, and such a run is not to be graded. Give a run at
least 1800 s: firmware that uses up Renode's 860 s of processor time is a fail, and a shorter limit makes it a void.
