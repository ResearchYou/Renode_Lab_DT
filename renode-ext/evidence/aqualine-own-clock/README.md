# AquaLine with a clock per machine (29 Dec 2026)

Question: does the shared clock of `mach create` (spike `../../spikes/own-clock`) change a verdict
of a scenario that was measured with it? AquaLine was asked first: six STM32F407 on one UART hub,
quantum 100 us, serial execution, tree `audit/aqualine` at 742565b9, level 1.

## What was found

1. **With own clocks the reference solution fails 15 of 30 checks** (`oc01`: image = 742565b9 with
   `emulation CreateMachineWithClock` in place of `mach create`, nothing else). 17 of the 19 rows
   of the first pack change their failed set (`oc01-diff-l1.tsv`).
2. **None of the other parts of the repair helps** (`oc02`: one image, the variant chosen by
   `AQL_OC`): `clock`, `clock+hook`, `clock+hub` and `all` fail the same 15 checks; `stock` on the
   same image passes (`oc02-five.tsv`).
3. **The bus loses nothing. The PLC's own scheduler stops dispatching.** The node clocks are right
   and no longer quantised (`N1 SENT t=31015` against `t=31000`). After the boot exchanges the PLC
   sends nothing for 860 ms, then only what hangs on the absolute 1 s HMI slot
   (`poll-period` median 1012 ms against 201 ms; 119 requests in 30 s against 542).
4. **Cause, in the scenario's given firmware** (`reference/firmware/src`, the same code in the
   starter): `main.c:45-48` reads the clock, then calls `sched_due()`, whose `slot_due()`
   (`sched.c:243-257`) reads the clock again and returns that later reading for an overdue item
   ("never in the past"). `due <= now` then holds only if both readings are the same microsecond.
   `sched.c:311` and `:341` compare in the same way. The clock is `k_cycle_get_64()` in
   microseconds. With `mach create` the clock that n0 reads stands still within its turn, so the
   two readings are equal and the polls run. With an exact clock they never are.
5. **Confirmed by repair** (`oc03`, flown by the reviewer): 13 changed lines in `main.c` and
   `sched.c` (`schedfix.patch`: one clock reading per decision, passed down) and the reference
   passes on `stock`, `clock` and `all` (`oc03-three.tsv`), with `poll-period` median 201 ms on
   each.

So the scenario's given scheduler works only on a clock that does not move between two readings.
Renode's shared clock is such a clock; a cycle counter at 168 MHz is not. The twin passed firmware
whose polls, by this reading of the code, would starve on the board. **Not measured on hardware.**

## What this does not say yet

- Nothing about the 157 rows of the recorded matrix: they were flown with the shared clock, where
  the scheduler works. Whether a verdict changes between the two clocks once the scheduler is
  repaired is flight `oc04` (both packs with the repair, `AQL_OC=stock` and `AQL_OC=clock`, 354
  rows), started 29 Dec 06:21, ended 09:09; see the next section.
- Nothing about the 11 other multi-machine scenarios.

## Files

| File | What |
|---|---|
| `ownclock.patch` | oc01: the one change to `trusted/tools/gen_resc.py`, plus `OwnClock.cs` |
| `oc02.patch` | oc02: `AQL_OC` = stock, clock, clock+hook, clock+hub, all; adds `SyncedUARTHub.cs` |
| `schedfix.patch` | oc03: the repair of `main.c` and `sched.c` |
| `oc01-diff-l1.tsv`, `oc02-five.tsv`, `oc03-three.tsv` | the rows and their verdicts |
| `oc01-report.md`, `oc02-report.md` | the workers' reports (DeepSeek), with log lines |

Run directories on the relay: `~/lab-runs/oc01`, `oc02`, `oc03`, `oc04`. Images
`renode-lab/aqualine:oc01` (sha256:2fc6ea8f...) and `:oc02` (sha256:b7edef40...).

Checked by the reviewer: the source lines of point 4 read in the tree; `oc03` flown and its three
rows' scripts checked for their variant. Not reflown by the reviewer: `oc01` and `oc02` (the
`reference@clock` row of `oc02` reproduced `oc01` with equal log md5).

## The matrix on both clocks (`oc04`, 29 Dec 06:21 to 09:09)

All of AquaLine's level 1 rows, every tree carrying the repair, image `oc02`, flown once with
`AQL_OC=stock` (shared clock) and once with `AQL_OC=clock` (a clock per machine): 19 first-pack
rows and 158 matrix rows on each.

- **Verdicts: no row differs.** 158 of 158 matrix rows and 19 of 19 first-pack rows have the same
  verdict on the shared clock, on own clocks, and (for the 156 + 19 rows it holds) in the recorded
  flight of `aql21`. 152 fail and 6 pass on each clock; no mutant survives on either.
- **Failed checks, repair on the shared clock against the recorded flight:** 2 of 156 rows differ.
  `dose_ki_6@p0` passes `dose-response` (rise 16 mL/h, need 16; recorded 15), and
  `bus_reads_tank_ten_times@p0` also fails `hmi-heartbeat`. Both remain failed rows.
- **Failed checks, own clocks against the shared clock:** 13 of 158 rows differ, all of them rows
  of six bus and timing mutants plus two single rows (`arm_crc_request_wrong`, `bus_gap_in_frame`,
  `bus_polls_third_rate`, `bus_pump_poll_700ms`, `bus_reads_tank_ten_times`, `dose_ki_6`;
  `dose_target_90@p211`, `alarm_word_zero@p0`). For the bus mutants EXPECTED already names a
  "sometimes" set that hangs on the start phase.
- **One row shows the validator, not the firmware:** `alarm_word_zero@p0` fails `pump-overtemp` on
  own clocks with `no STATE lines in the VFD fault at 13.0 s`. That is a sampling window of the
  validator that the nodes' exact clocks miss; it would have to be repaired before own clocks could
  be the scenario's clock.
- Against EXPECTED (`labkit.matrix compare --level 1`): shared clock 1 mismatch (`dose_ki_6`), own
  clocks 3 (`arm_crc_request_wrong`, `alarm_word_zero`, `bus_reads_tank_ten_times`); the recorded
  flight had 3 against the EXPECTED of its day.

| file | what it is |
|---|---|
| `oc04-matrix-diff.tsv` | the 15 rows whose cell differs in any of the three flights |
| `oc04-compare-shared.txt`, `oc04-compare-own.txt` | the two comparisons with EXPECTED |

## The other scenarios (`oc05`, 29 Dec 07:20 to 08:47)

The same question for every scenario whose machines are made by the kit, through an overlay image
that makes `Resc.mach_create` emit the own-clock call when `LABKIT_CLOCK=own` (`ownclock_kit.py`;
the images of record are not rebuilt and no tree is changed). One reference row, one seed, flown on
both clocks: `oc05-sweep.tsv`.

- Pass on both clocks: VoltChain, QuakeNet, SkyPatch, GridSync, CarpatSat, ColdGate.
- Fail on own clocks: AquaLine (above), PressGuard (9 checks; earliest symptom a spurious IO
  time-out at 2.847 s; cause not known on 29 Dec 09:20).
- Not reached by the overlay: GhostTag, HALO, VanGate, UndaVerde write `mach create` themselves.
- **`CreateMachineWithClock` is not a drop-in for `mach create`:** it leaves no machine selected.
  Two scripts that rely on the selection stopped at `No such command or device: machine`, and their
  rows came back as not-run and void, which reads like a hang of the scenario. The overlay now adds
  `mach set "<name>"`. The spike's `OwnClock.cs` should select the machine itself.
- "Applied" was checked from each run, not from the generator: the script where it is kept,
  otherwise values that differ between the two rows of one seed. GridSync has no medium between
  its machines and no value differs; there it rests on the first try's script.

## The four scenarios that write `mach create` themselves (`oc07`, 29 Dec 09:16 to 09:44)

GhostTag, HALO, VanGate and UndaVerde were reached without touching their generators: a wrapper
(`renode-clock.py`, 107 lines) stands where the Renode binary stood and, with `LABKIT_CLOCK=own`,
runs a copy of the script in which every `mach create "X"` is `emulation CreateMachineWithClock "X"`
and `mach set "X"`. It writes one line per start with the number of lines rewritten and left.
Table: `oc07-sweep.tsv`. One flight per row; spread between flights was not measured.

- Calibration first: AquaLine's unrepaired reference passes through the wrapper on the shared clock
  and fails the same 15 checks on own clocks as in `oc05` (6 lines rewritten, 0 left).
- All four references pass on both clocks: GhostTag (11 machines, 11 rewritten), HALO (2),
  VanGate (5), UndaVerde level 3 (4). No row has a line left and none holds `No such command`.
  Checked by the orchestrator from the rows: verdicts and check counts in each `results.json`,
  the wrapper's line in each row's output, machine counts against `oc05`'s survey.
- The measurements move, which is the evidence that the clocks were in use. VanGate's door-routing
  delay is 66 µs in all 8 changes on the shared clock (minimum = median = maximum) and 400 to 504 µs
  on own clocks; its largest UDS latency goes from 338 to 510 µs. UndaVerde's corridor offset goes
  from 0.80 to 1.32 ms against a limit of 5. A delay with no spread at all is what a clock that
  stands still within a turn produces.
- The wrapper sees script files only. A machine made at run time from Python or a monitor command
  would not be counted; none of the four does that.

State after both sweeps: of 12 references with more than one machine, 10 pass on both clocks as they
are, AquaLine passes after the repair of its given scheduler, PressGuard fails 9 checks (cause in
work on 29 Dec 09:50).

## PressGuard's cause (`oc06`, 29 Dec 09:16 to 10:20)

Report: `oc06-pressguard-report.md`; the confirming change to the spike's hub: `oc06-bus-hub.diff`.

- PressGuard's harness puts the plant, channel A, channel B and the HMI on one UART hub
  (`trusted/tools/gen_resc_hmi.py:92-95`, `gen_resc_net.py:122-125`). A and B are the same program,
  start together and send at the same instant: both log `OUT 2840047` on own clocks, both
  `OUT 2840028` on the shared clock. Nothing arbitrates the wire.
- On the shared clock each machine's bytes reach the hub in one piece per turn, so frames stay whole
  and the plant's log holds 0 `error=` lines. On own clocks the plant reports
  `IO 2840032 conn=B error=sequence`, then `error=timeout` (72 `error=` lines in segment P), and 9
  checks fail.
- Confirmation: with a hub that lets one sender's burst through before the next one's, the reference
  passes all 17 checks on own clocks and on the shared clock, with 0 `error=` lines. The bytes on the
  wire were not captured; the interleaving is inferred from the equal send times and from this result.
- The spike's time-ordered hub (`CreateSyncedUARTHub`) makes it worse (15 checks fail): ordering
  equal-time bytes by time interleaves the two frames from the first one.
- So the reference is not at fault and neither is the clock: the scenario's network has two stations
  talking at once on one wire, and the shared clock's turns hid it. A board would show the same
  collision if the four stations really shared a line. The repair belongs to the scenario (a line per
  channel, or a rule for who talks when), not to the simulator; it has not been made.
- Seen on the way: the plant sends its inputs every 8.56 ms on own clocks, not every 8 ms
  (`trusted/plant/src/main.c:380`, a period compared against a loop that wakes each millisecond).
  No check fails for it.

Both scenarios that fail on own clocks fail for something the shared clock was hiding in the lab's
own code: a given scheduler that needed two clock readings to be equal (AquaLine; the file is
handed to the student and is also in the reference) and a wire with no access rule (PressGuard's
harness). In 12 references, no failure was traced to the part of a solution the student writes.
