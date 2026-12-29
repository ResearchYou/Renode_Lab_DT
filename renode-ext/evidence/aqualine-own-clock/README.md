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
  rows), started 29 Dec 06:21; its comparison is added here when it lands.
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
