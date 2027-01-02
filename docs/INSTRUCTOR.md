# HALO instructor notes

State of 2026-12-25. The command script, several limits and the validator changed that night. Two
runs have used them (commit 965443c, both levels): `hc15rv-ref`, the reference at twelve phases, which
passed all 24 times, and `hc15rv-b3red`, three trees at phases 0 and 5000. The mutants have not run.
"Measured" in section 2 means runs hc11 to hc13 (29 reference logs), replayed through the present
validator; "predicted" means read from the code or computed by
[test_b3_model.c](../trusted/tests/test_b3_model.c).

## 1. Who writes the evidence

Every check reads `HALO_EV` lines that the bus controller (BC, node n1, trusted) prints on its USART2.
Participant firmware runs only on n0 and has no wire to that UART. It can influence a line only
through the frames it sends. Text from a LOG frame is printed in hexadecimal, so a frame cannot forge
a line.

| Check | Source line, written by | Can participant firmware write or alter it? |
|---|---|---|
| `build` | exit code of `west build`, harness | No. It is built as an unprivileged user in a copy. |
| `run-completes` | `end`, printed by the BC on its own clock; Renode's end marker with a random word; processor seconds, harness | No. Firmware can only make it fail. |
| `boot` | `hk`, BC time stamp | No. Only by sending an HK in time, which is the requirement. |
| `hk-deadline`, `hk-latency` | `sync`, `hk`, `hk-orphan`, BC time stamps | No. The HK must carry the frame number of a SYNC already sent; an earlier guess is an orphan and fails. |
| `no-safe-mode` | the same lines | No. |
| `hk-consistent` | `hk chk=`, the BC recomputes the CRC over the values received | **Partly.** The firmware supplies both the values and the CRC. A snapshot computed on the spot always passes, without any shared data. |
| `meteo-fresh` | `hk mt= p= tc=`, compared with the BC's own model | **Partly.** The firmware supplies the time stamp; it must lie within -350 to +100 ms of the BC's clock and the values must fit it. A constant or future stamp fails since 2026-12-25. |
| `science` | `sci-out`, the BC decodes and compares with its own samples | No. |
| `uplink` | `cmd`, `ack`, `hk pcrc= cmds=`, compared with the BC's plan | No. |
| `dump-log` | `log text=`, compared with the commands the BC sent | **Partly.** The text must name the commands, so filler fails since 2026-12-25; firmware that writes the text from a command list instead of the logbook passes. |
| `trace` | `trace ev=` | **Yes.** The events come from the firmware and nothing independent exists to compare with; only form and age are checked. |

One check of twelve (`trace`, 2 of 102 points) rests on evidence the participant writes, and three
more accept content that did not come from the intended mechanism. They are kept for these reasons:
`hk-consistent` and `meteo-fresh` still catch the honest mistake they are for (a torn or stale
snapshot), `dump-log` still needs the flush to work beside the meteo task, and `trace` is a
debugging aid. To make `trace` trustworthy the harness would have to record context switches from
Renode (an execution hook on `z_arm_pendsv` in n0) and compare; that is not done.

## 2. Limits and margins

Margin = (limit - worst value of a correct firmware) / limit. The rule is at least 25 %.
[margins.json](margins.json) has the numbers of the present images (`hc25`), three runs a level, written by
[margins.py](../trusted/margins/margins.py); the table has the worst of many runs, some on older plans.

| Limit | Requirement it comes from | Worst reference value, draws | Margin |
|---|---|---|---|
| HK within 2.0 ms | mission rule in the story: "within 2 ms" | 0.907 ms, 29 runs x 990 frames | 55 % |
| HK max 1.8 ms | 90 % of the deadline, an early warning | 0.907 ms, same | 50 % |
| HK p99 1.4 ms | 70 % of the deadline | 0.602 ms, same | 57 % |
| first HK by 0.5 s | "answer the first SYNC by 0.5 s" | about 0.10 s | 80 % |
| 3 missed HK in a row | safe-mode rule in the story | 0 missed | - |
| snapshot age 350 ms | 2.5 meteo periods + 100 ms clock offset | 190 ms | 46 % |
| 2 Pa, 2 cdeg | half a second of flight | 0.49 Pa, 0.50 cdeg (rounding) | 75 % |
| ACK within 50 ms | statement | 2.2 ms (old plan); model 7.7 ms for the slowest correct design | 84 % |
| new CAL table 250 ms after its ACK | two meteo periods + 50 ms | 138 ms | 45 % |
| SCI_OUT within 300 ms | 15 block periods | 30 ms | 90 % |
| coded size 62 % of raw | link budget; raw is 100 % | 46.3 %, all 258 blocks | 25.3 % |
| dump within 1.0 s | ground-station retry time | 92 ms | 91 % |
| newest trace event 250 ms | statement | 103 ms | 59 % |

The whole matrix of `hc25` (commit `1fddf450`, 111 rows a level, `~/lab-runs/hc25mx`) does what
`trusted/mutations/EXPECTED` says, with no survivor and no void run. Its pack comes from
`trusted/tests/pack.py LEVEL OUT`; the control pair left `bc_evidence.log` and `fc_console.log` byte
for byte the same at both levels.

In `hc15rv-ref`, on the present plan, the worst HK was 0.707 ms and the worst p99 0.643 ms: 61 % and
54 % of margin, and no phase came out worse than the others.

Flags:

- **Coded size was 60 % (23 % margin)** and is 62 % since hc23. The 258 blocks are the same in every run,
  so these longest blocks are exact: the reference 474 bytes (46.3 % of raw), a fixed `k` of 4 to 7 at
  most 521, of 8 584 (57.0 %), of 9 648 (63.3 %, fails). So the check does not require the search for the
  best `k`, and the statement does not either.
- **HK p99 was 1.0 ms and is 1.4 ms.** A correct firmware that computes `param_crc` on demand has a
  p99 of up to 1.009 ms, so the old limit failed it by 0.9 %. The margin of that design is now 28 %.
- **HK max, one persona firmware reached 1.591 ms**, 12 % under the limit. It computed the CRC on
  demand and passed. Look at this number again in the first runs.
- **Snapshot age was 250 ms (24 % margin)** and is 350 ms, because the clocks of the boards differ by
  up to 110 ms. The nearest rejected behaviour, publishing every fourth tick, is 400 ms.
- No limit is taken from the reference. No check rests on one frame except `boot`; `trace` rests on
  one reply at level 1 and seven at level 2.

## 3. What fails each check, and only it

Rows of [EXPECTED](../trusted/mutations/EXPECTED). **Measured, at phases 1250 and 8750 of both levels**
(runs `hc18-l1-end`, `hc18-l2-end`): `reference` and `isr-cheap` pass; `starter`, `persona_min`,
`fc_stops`, `tx_enable_late` and `hk-from-isr` fail what their rows name. One prediction was wrong:
the starter at level 2 also fails `science`, because its deadlock at the first DUMP_LOG stops the science
thread. The check left the level 2 baseline and is `sometimes` in the row: on older plans it passed at phase
0. Measured on hc15 (`hc15rv-ref`, `hc15rv-b3red`): the reference at twelve phases, `ref_plus_b3` at two.
At level 2 also `no_lock` (passes), `starter_no_lock`, `hk_tail_slow` (`hc18-l2-six`) and `bus_flood`
(`hc18-l2-flood`), all as predicted. All other rows are predicted, not run on the present plan.

Mutants that end the run early (both levels, `trusted/mutations/jump_to_nowhere.patch`):

| Mutant | EXPECTED row | What happens |
|---|---|---|
| `jump_to_nowhere` | `always=run-completes sometimes=-` | the reference's `bus_sched_thread` calls `0x60000001` for SYNC frame 401 (4.1 s); labkit stops the run at once, `run-completes` fails naming the address, and no other check is judged |

| Check | Nearest wrong firmware that fails it alone |
|---|---|
| `run-completes` | `bus_flood`: bytes on the bus without end after 9.39 s of correct flight |
| `boot` | `boot_late`: first HK for the SYNC at 0.50 s |
| `hk-deadline` | `hk_drop_one`, `hk_drop_two`, `hk_twice` |
| `hk-latency` | `hk_tail_slow`: 5 % of the HK near 1.6 ms |
| `hk-consistent` | `torn_publish` |
| `meteo-fresh` | `meteo_slow` (400 ms), `meteo_3pa`, `meteo_old_values` |
| `science` | `raw_science`, `science_fixed_k9` (63 %), `science_one_sample`, `science_twice`, `science_skip_one` |
| `uplink` | twelve rows, among them index 64, op 5, a table 1 Pa off, an ACK 55 ms late |
| `dump-log` | `dump_stub`, `dump_no_commands`, `dump_no_last`, `dump_slow` (1.02 s) |
| `trace` | `trace_frozen`, `trace_63` |
| `no-safe-mode` | none: three missed HK always fail `hk-deadline` too |

`no-safe-mode` is redundant for pass or fail. It is kept because its 10 points separate a flight that
is late from one that is lost. `hk_drop_two` and `hk_drop_three` sit on the two sides of its limit.
The 300 ms science limit has no row of its own: with two buffers a block that waits 300 ms makes the
next ones disappear, so missing blocks are seen first.

There is no host-side test suite for participant code, so the question "right on the host, wrong on
the target" does not arise here.

`tx_enable_late` is a race. As first written it struck at some phases only; since hc17 the mutant waits
150 us in the gap, longer than the simulation's time step of 100 us, so a received byte falls into it.

`ack_slow` also fails `science` at phase 8750: its 55 ms `k_msleep` after a CAL command runs in the
uplink thread (prio 4), so frames received meanwhile wait in `rx_q` and the uplink thread drains them
before telemetry (prio 8) can take one out.  The science pass sends one block every 20 ms and the pool
has two slots, so three blocks in the sleep window lose the third.  CAL at 3.0, 3.5 and 4.0 s meets
blocks 61 (3.06 s), 86 (3.56 s) and 111 (4.06 s) at phase 8750 (the sleep ends near 3.064, 3.564 and
4.064 s), while at phase 1250 it ends near 3.056, 3.556 and 4.056 s and covers only two blocks.  Level 2's
CAL at 8.5 s meets block 236 (8.56 s) the same way at 8750.  The row is therefore `sometimes=science`
at both levels (runs `hc23-l1-p8750-12251215`, `hc23-l2-p8750-12251215`; host twin `trusted/tests/halo_twin.py`, written after the runs: it explains them, it did not predict them).

**The lab cannot grade a missing lock around a short copy.** `no_lock` passes; it is `not-required`, and the
statement says why. The copy is one load-multiple and one store-multiple. A Cortex-M4 can take an interrupt
inside either; Renode takes one only between translated blocks, which end at a branch or where the time
slice ends (`cpu-exec.c` of its tlib), and bytes from the other board arrive at the 100 us slices only.
We tried to make it visible (`hc20-exp-lock`): a snapshot of 144 bytes instead of 16, copied by `memcpy`,
without the lock. In 99 publications no bus interrupt fell into the copy, and all 990 HK were consistent.
The copy takes about one hundredth of a slice (estimated from its instructions), and nothing on the trusted side can place an interrupt
inside a slice. A longer copy would be there for the grader only. Ask for the lock when you review.

## 4. Commands in the interrupt (B3)

The model gives the worst HK over 40 phases for a cost per NOP in the receive interrupt:

| Cost per NOP | Example | Worst HK, best to worst phase | Verdict |
|---|---|---|---|
| 420 us | the starter, whole CRC on demand | over 6 ms | fails at every phase |
| 220 us | `ref_plus_b3`, half of the CRC cached | 3.4 to 4.0 ms; measured 3.94 ms at phases 0 and 5000 | fails at every phase |
| 140 us | - | 2.2 to 2.7 ms | fails at every phase |
| 100 to 120 us | - | 1.5 to 2.4 ms | depends on the phase |
| 80 us or less | whole CRC cached, [isr-cheap](../accepted/README.md) | 1.2 to 1.7 ms; `isr-cheap` measured 1.22 ms at phase 0 and 0.68 ms at 5000 | passes |

So a participant may keep commands in the interrupt if they make them cheap. That is accepted: the
requirement is the deadline, and 16 commands then hold interrupts for about 1 ms. The band from 100
to 120 us gives a verdict that depends on the phase; no known firmware is in it. The costs of 220 and
420 us come from hc14 ACK times; the others are not measured.

[hk-from-isr](../redteam/README.md) shows the other way round the lesson: answering SYNC in an
interrupt above the command interrupt meets every HK deadline with B1 and B3 still in the code. It is
a legal design on "observable behaviour only". Ask the participant to explain it.

## 5. Void runs

Before any check, [run_end.py](../trusted/tools/run_end.py) asks labkit's completion rule who ended the
run; [run_renode.py](../trusted/tools/run_renode.py) starts Renode and holds it to its limits. The BC
prints `plan` before it listens to the flight computer and `end` 20 ms after the last SYNC,
at 10.014 to 10.015 s of its own clock in the twelve runs of `hc15rv-b3red`, whatever the flight computer does.

**The run lasts 10.6 s because that clock can be late.** While `sci_isr` reads a long reply, the 2 kHz tick
of the BC waits, and a second tick in the same interrupt is lost. In `hc21-exp-raw` (raw science blocks) the
BC was 0.16 s behind at 10.1 s of virtual time and its end came after the run had ended: `raw_science`
failed `run-completes` with a message about loops, and not `science`. Until hc21 the slack was 0.085 s.
No reply the size limit allows does this: with the reference the BC was 1 ms behind and with a fixed `k` of 8,
the longest allowed, 2.5 ms (`hc21-exp-ticks`, tick counters read at 10.1 s). The FC was 85 ms behind in both.

| What happened | Result |
|---|---|
| Renode reached its end marker and the BC logged `end` | the checks are judged |
| the BC booted and did not log `end`; or Renode used up its memory (1100 MiB) or its output (64 MiB); or the FC's code jumped to an address without memory | `run-completes` fails, nothing else is judged, exit 1 |
| Renode used up its processor budget and the FC used it up: less than half of the run was reached, the FC was found busy for more than half of the time, or the run got stuck later (the slices after one step cost more than five times the dearest before it) | `run-completes` fails, nothing else is judged, exit 1 |
| Renode used up its processor budget and none of that holds | void: the grading machine was probably busy |
| Renode crashed, hit the wall clock limit (1200 s) or did not reach the marker; the BC logged no `plan` | void |
| the BC does not build, `drops` is missing or not 0, SYNC lines are missing, the validator crashes | void |

Void is labkit's `infrastructure_error`: exit code 3, no verdict. `drops` is not an ending: it counts lost
evidence lines, and lines lost in a flood that the firmware sent do not void a run that ended. Tests:
[test_lab_results.py](../trusted/harness/test_lab_results.py). `link_drops` in the `end` line (replies the
BC had no room for) is only a warning; it was 0 in the 36 runs on the present plan.

**Processor budget: 290 s.** Three times the dearest accepted design (`no_lock` at level 2, 95.3 s,
`hc25mx`), up to the next 10 s. The reference used 84.7 s at level 2 and 82.9 s at level 1 (`hc26-a`,
one processor). A grading machine about three times slower than that still finishes. The same figure is
the default of `run_bc.sh`. `results.json` holds `run.renode_cpu_s`, `run.renode_peak_mib` and the
processor seconds and busy share of each slice (`renode_slice_cpu`, `renode_slice_busy`).

**Ten slices, no busy limit.** The run script runs in ten whole-quanta slices and prints a mark at the
end of each, with the number of instructions of n0. No share of the processor stops a run: the reference
itself is awake half of the time in the science pass (slices 3 and 4, `hc26-a`). The marks say who used
up a budget. Boot makes the first slice dearer in host time (7.5 s against 4.1 s for the second), but
less than the science slices (about 15 s).

**A reset of the chip** reloads the vector table (a Renode macro in the script) and keeps flash and RAM.
The BC, its plan and its log carry on. The count of instructions starts again at each reset, so a loop of
resets looks idle to the busy share: if such a run used up the budget after half of the run, it would be
void. On an unloaded machine it does not use it up (`reset_loop_late`, 199 s, `hc26-a`).

**What a loop that never sleeps costs here** (`hc26-a` unless named, level 2, of 290 s):

| Row | Processor seconds | Verdict |
|---|---|---|
| `never_sleeps`, a loop that reads the cycle counter, from boot | stopped at 290 s, at 6.4 s of the run | fails `run-completes` |
| `never_sleeps_yield`, a `k_yield()` loop, from boot | 271 s | passes all checks |
| `loop_late`, the cycle counter from 1.0 s (`hc26-b`) | stopped at 290 s, at 7.4 s of the run | fails `run-completes` |
| the same with `k_yield()` from 4.8 s | 197 s | passes all checks |
| `reset_loop_late`, resets from 4.8 s | 199 s | fails checks, `run-completes` passes |
| the same from 1.0 s (`hc26-b`) | 249 s | fails checks, `run-completes` passes |
| `bus_flood` | stopped at 290 s, at 8.5 s of the run | fails `run-completes` |

So a `k_yield()` loop in a right firmware is not caught, and on a machine 7 % slower `never_sleeps_yield`
fails `run-completes` as found busy. What the participant reads for `bus_flood` names resets, interrupts
and `k_yield()`, not endless sending.

**Memory limit: 1100 MiB, `--plain`, standard input held open.** Run `hc17-exp-ref` (image hc16-l2, the
reference at phase 1250, one pod) flew the same firmware three times. The evidence log of the bus
controller was the same byte for byte each time.

| Renode started with | Wall clock | Processor | Memory at most |
|---|---|---|---|
| its console, standard input at end of file (until hc16) | 90 s | 170 s | 1628 MiB |
| `--plain`, input open, two processors | 79 s | 80 s | 693 MiB |
| `--plain`, input open, one processor | 77 s | 77 s | 692 MiB |

The limit is 1.4 times the highest peak of 38 rows on hc18 and hc19 (746 MiB; the reference 690). It has to
be below the container's memory, or the kernel ends the pod and every result is lost: give a run 1400 MiB
and one processor. `bus_flood` ends at the processor budget and stays under 800 MiB (`hc26-a`: 769 MiB).

**Output limit: 64 MiB** for Renode's log and the two consoles together; a normal run writes less than 1.
`log_flood` writes to a register USART3 does not have, and Renode logs a warning per write. On hc20 such a
loop took the container over its memory and no result came back (`hc20-exp-mem3`). It is a red-team row:
its run must fail `run-completes` and leave a report. What made `bus_flood` reach 4 GiB on hc16 was Renode's
console, which grew by some 10 MiB a second, not the flood.

## 6. Size and a harder level

Starter to reference, lines added plus removed: uplink 54, meteo 52, params 33, infobus 32, logbook
29, bus_sched 8, main 6, halo.h 5, log_share 5, trace 5: **229**, under the 250 allowed. Level 1 needs
all but logbook: 200. Persona solutions have 16 to 204 lines.

Both levels are too easy for the personas: six of six passed at each, most without a hint. A third
level on top of the present starter would need about 350 changed lines, over the limit. It should
therefore start from the **level 2 reference**, with B1 to B3 repaired, and add three problems:

| Problem | Stimulus | Correct repair | Lines (estimate) |
|---|---|---|---|
| Overload: the coder needs 8 to 12 ms a block because `group_bits()` counts bits one by one | 100 blocks every 8 ms | cost from a sum of `u >> k`, one pass per `k` | 25 |
| Two parameters that must change together | new op: PARAM_STAGE, then PARAM_COMMIT at a given SYNC frame; the HK of that frame carries the new `param_crc`, the one before it the old | staged table, swap in `bus_sched` | 50 |
| Slow persistence: the 4 KB CRC-32 becomes real and its result is returned | 8 persist commands in one block, ACK limit 50 ms, result limit 1 s | worker thread below telemetry that merges requests | 55 |

About 130 changed lines. It needs a new BC plan, two ops in `halo.h`, a starter chosen by the image's
`HALO_LEVEL` and cluster runs, so it is designed here and not implemented.

## 7. Realism questions participants ask

- The HK takes about 0.6 ms at rest because the frame is sent with polled UART output.
- UART bytes arrive almost at once: Renode does not model the baud rate.
- `k_mutex_lock` in an interrupt handler, as in the starter, is not legal in Zephyr. It is part of B3.
- Blocks of 16 commands without waiting for each ACK are how a ground station uses a short pass: a
  round trip per command would waste it. The bench fills the script with NOPs to load only the
  command path.
