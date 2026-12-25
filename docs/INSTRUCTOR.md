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

"Reference" is the worst value over the runs. The margin is the unused share of the tolerance. All
179 runs of the twin pass 17 of 17: 141 phases over the whole range (every 1000 us and every 2500 us),
and 38 more after the last change of the stimulus, among them every 100 us from 97600 to 99900.

| Limit | Requirement it comes from | Reference | Margin |
|---|---|---|---|
| pair gap, median 100 ms +-10 | "arrive on a 100 ms grid" | 100.0 (run, 20; twin) | 100 % |
| pair gap, p95 130 ms | one slot may slip by a third | 100.5 | 98 % |
| `READ_ALL` 20 ms after `SNAPSHOT` | the records must be of one instant: at the hill's ramp 20 ms is 1 A | 2.5 ms (run) | 88 % |
| `LIMITS` gap 150 ms | the PDU's 500 ms watchdog; one and a half 100 ms periods | 100 ms (run) | 33 % (was 17 % of 120 ms) |
| F6 found 380-470 ms | "timeout 400 ms"; one 10 ms tick each side, plus one `GET_BUS` exchange | 408-416 ms (run) | 77 % up, 100 % down |
| retry 180-220 ms | "200 ms later" | 199-204 ms (run) | 80 % |
| F4: 0/0 within 500 ms | "older than 500 ms: limits 0" | 292 ms (run) | 42 % |
| F4: back within 300 ms | three slots | 79 ms (twin), 8 ms (run) | 74 % |
| F5 re-read 105 ms | next slot at the latest, plus hop time | 24 ms (twin) | 77 %; **4 % for a BMU that waits for the next slot (101 ms, run)** |
| F9: 0/0 within 500 ms, back in 1 s | "0/0 for that round" | 17 and 103 ms (twin) | 90 % |
| 50 A for 120 ms before an opening | contactor rating; 120 ms is one slot and a tick | 45.6 A (twin) | **9 %** |
| opening within 500 ms after the hold | five slots | 170 ms (run), 190 ms (twin) | 62 % |
| `limits-table`, records at most 200 ms old | two slots | 0 wrong frames of 796 | 100 % |
| `status-report`, the same | two slots | 0 wrong frames of 393 | 100 % |
| no cell above 4.20 V | cell rating | 4.159 V | 82 % of the 50 mV above the first step |
| taper step within 200 ms | two slots | 1-91 ms (twin) | 54 % |
| cell 6 above 2.85 V | aged cell | 3.306 V | large; a flat 60 A limit ends below 2.8 V |
| no module above 60 degC | pad rating | 54.2 degC (run), 53.3 (twin) | 58 % of the 10 degC derating band |
| derating within 200 ms of 50 degC | two slots | -10 to 70 ms (twin) | 65 % |
| Renode below 1200 s of processor time | three times the reference | 399 s (run, bms11); 192 s (run, bms12b) | 67 %; slowest persona 386 s |
| chain busy below 40 % | room for retries of every request | 7.8 % | 80 % |
| SoC +-5 points in 90 % | see below | 2.7 points | 47 % |
| SoC +-2.5 points after the rest | the OCV correction | 0.87; 1.95 over 40 seeds (twin) | 22 % (section 4) |
| `STATUS` every 500 ms | five slots | 190 ms (run); persona 293 ms | 62 % |
| bleed ends 1.5 s into a drive | the 1 s duration plus half | 0.98 s (twin) | 35 % |
| cell 13 bled 0.5 s of the rest | "bleed in the rest window" | 3.0 s; persona 1.0 s | large |

Flagged, and what was done:

- **`LIMITS` gap, 17 %: changed.** 120 ms came from the reference's 100 ms. 150 ms comes from the
  watchdog: 500 / 150 leaves three missed frames before the PDU opens.
- **50 A before an opening, 9 %: kept.** It is a distance from the requirement, and a BMU that opens
  at the first legal slot is close to it by nature: the current falls 6 A in a slot there. The safe
  side is the time: opening later is allowed for 500 ms. The check
  judged the true current against 50.0 A while the BMU sees 0.5 A less, so a BMU that waits exactly
  120 ms after its first "49.9 A" could fail (the ramp passes 50.4 A at phase 30000). It now
  rejects above 50.6 A true, which no BMU can read as 50.0 A.
- **F5 re-read, 4 % for the next-slot strategy: kept, watch it.** The next slot is 100 ms later and the
  hops add 1 ms; the 5 ms are for that. With F8 out of the way every BMU that retries in its slot has
  77 %. If a next-slot BMU ever fails here, the requirement ("re-read quickly") allows 150 ms.
- **SoC after the rest, 21 % at phases 98600 to 99000: changed.** The `SNAPSHOT` there straddled the first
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
drawn seeds and passes only the one it recorded. The 54 mutants that seed 0 kills are killed on each of seeds 1 to 20
(`trusted/mutations/EXPECTED`). These numbers are the host twin's; the reference at seed 9 passed 18 of 18 in
the image as well (`bms12b-ref-s9`, 25 Dec 2026).

What each draw leaves of the limits, reference at seeds 1 to 40 (all pass 17 of 17):

| Draw | Range | Limit it moves | Worst of 40 seeds | Margin (seed 0) |
|---|---|---|---|---|
| start charge of the ordinary cells | 69 to 70 % | SoC +-5 points before the rest | 3.45 points | 31 % (47 %) |
| F4 time, capacities +-3 % | 21.6 to 23.0 s | SoC +-2.5 points after the rest | 1.95 points | 22 % (65 %) |
| start charge of cell 13, F5 | 87.7 to 88.3 % | peak of the charge, next step at 4.18 V | 4.160 V | 20 mV (21 mV) |
| the same | | first step at 4.15 V before the charge ends at 13 s | reached at 8.46 s | 4.5 s |
| the same, phase | | taper step within 200 ms | 97 ms | 51 % |
| capacity of cell 6 | 10 Ah +-3 % | cell 6 above 2.85 V | 3.297 V | large |
| F7 time | 33.4 to 33.9 s | 50 A for 120 ms before the opening | 46.2 A | 8 % (9 %) |
| 51.4 A for 0.4 s, 0.25 s after F7 starts | fixed | the same: no opening may fall into it | the shunt reads 50.9 A | 9 steps of 0.1 A |
| cell 10 starts 1.1 points above its module, one capacity in module 3 | fixed | bleed only above 15 mV | about 10 mV in the rest | 5 mV |
| phase | | derating within 200 ms of 50 degC | 81 ms | 60 % |

- **The SoC limit after the rest went from 2 to 2.5 points.** The BMU counts cell 6 with 20 Ah and it has
  10, so a right estimate drifts 2 points until the end of the climb. In seed 0 F4 falls into a 20 A pulse,
  the BMU counts that current on while the pack is at 0 A, and the estimate gets 1 point back: luck
  the fixed stimulus gave to everybody. Without the OCV correction the error is at least 3.25 points
  (seed 0; 3.86 on drawn seeds), so the limit still lies between the two.
- **Cell 13 has no drawn capacity:** by estimate 3 % would move its peak by 4 mV, and the draw of its charge does that already.
- **Sensor noise is not built.** 1 mV on cell 13 moves the taper step by 70 ms, on top of 97 of 200 ms,
  and 0.1 degC does the same to the derating. It would need wider limits and catches nothing the
  seed does not.

## 5. Levels

Level 2, the whole BMU: 749 changed lines from the starter to the reference (`bms.c` 311, `chain.c`
158, `proto.c` 280). Two of six novice personas passed it. Level 1 (`LAB_LEVEL=1`): 195 changed lines in
`proto.c` (SoC, limits, protection); the untouched starter passes 10 of 18 checks (17 of 34 points).
Its host suite and the twin tell it apart from a finished tree (`trusted/tools/tests/test_levels.py`).
No persona has tried it.
