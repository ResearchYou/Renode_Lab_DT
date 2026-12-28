# What is trusted, and what the build has measured

## Parts
| Part | Trusted | Firmware can influence |
|---|---|---|
| [`MeterPeer.cs`](../trusted/renode/MeterPeer.cs): registers, stimulus, log | yes | which registers it touches, when, the bytes it sends, how many instructions it runs |
| [`meter.py`](../trusted/model/meter.py): draws, host model, `evaluate` (the validator). Copied in qt06 from the hub `Renode_Lab_DT-factory` a6c3be5a (`plans/tickless/l2`), which carries qt04's pulses of one instant and qt05's deferred answer; repaired from the twin in qt06 (`DEFER_WAKE_US` 0, `POLL_WAKE_INSTR` 1453, poll due from the parse tick); this copy is the one in use | yes | nothing |
| [`gen_plan.py`](../trusted/tools/gen_plan.py): the plan; it writes every `p.reqs` frame of the draw, so the two command-3 frames arrive without a change | yes | nothing |
| [`judge.py`](../trusted/tools/judge.py): log and plan in, verdict per check out; no END at the end of the log is void; level 2 checks come from `meter.CHECKS_L2` (including `deferred-deadline`) and `plan_from_text` parses command 3 through `meter.parse_request` | yes | the log's firmware lines |
| [`proof.py`](../trusted/tools/proof.py): a level's reference runs, worst values and margins | yes | nothing |
| [`meter_io.c`](../firmware/src/meter_io.c), `main.c`, `meter.h`, `prj.conf`, overlay, `CMakeLists.txt` | replaced before a build | runs in the firmware's address space |
| console (UART4) | not graded | all of it |

The firmware can also reach the NVIC and the peer's registers directly; the log is a host file it
cannot write. `MARK` (offset 0x10) exists only in a plan with `marks 1` (measurement plans).

## Registers (peer at 0x50000000, pulse line NVIC 62)
`PERIOD_MS` 0x00 R, `START` 0x04 W, `PULSES` 0x08 R (clears, lowers the line, saturates at 15),
`TEMP` 0x0C R. The given interrupt masks line 62 and `meter_pulses_take()` unmasks it, so a
thread may do the read.

## Log
`<t_us> KIND ...`, kinds as SPEC section 2; `ANS` carries the time of its first byte; nothing is
written after `END`. `SAMPLE instr=` every 100 ms is the CPU's own `ExecutedInstructions`. Over
2 000 000 in one sample: `CUT`, then the CPU is halted and the run goes on to `END`.

The given `meter_start()` sleeps one tick before it writes `START`: the write is 2 to 4 us after a
tick edge (run `qt02-q1`, probe [`start_edge`](../trusted/smoke/probes/start_edge.c), n=80 each,
ticking and tickless).

## Participant side
`src/meter_pure.c` and `src/app.c` (stubs in [`firmware/src`](../firmware/src)) and `app.conf`.
Host suite: `bash firmware/tests/run.sh [level]`. References: [`reference/`](../reference), the
participant's files only. Wrong firmwares: [`trusted/smoke/wrong/`](../trusted/smoke/wrong).
Proof tables: [`MEASUREMENTS.md`](MEASUREMENTS.md).

qt07 row lists: [`trusted/mutations/EXPECTED`](../trusted/mutations/EXPECTED) level 2 has 41
patches (32 rebased older rows, 8 deferred rows and the on-target `defer_ignores_cmd3_on_target`
under `#ifdef __arm__` in `meter_parse_request`) and 8 accepted alternatives; all are packed
against the image's given tree by the relay and never copied into the image. No trusted tool,
model or peer file changed in qt07 except `grade.CPU_BUDGET_S`, now 50 s at both levels:
the reference used up to 13.531 s at level 1 and 11.265 s at level 2 on the qt07b margins
runs, less than three times 40 s / 30 s; the images of record `qt07d-l1/-l2` were built
with 50 s.

## Measured (Zephyr 4.4.1, Renode 1.16.1; runs `qt01-*`)
100 instructions are 1 us. Tickless unless said.

| Quantity | Assumed | Measured | n, min / median / max | Run |
|---|---:|---:|---|---|
| boot to `START`, instr | 15 000 | 10 812 | 4 smoke runs, 10 417 / 10 647 / 10 876 (both kernels) | cost2, fix1 |
| boot to `START`, us | 500 | 108 | 104 / 106 / 108 | cost2, fix1 |
| tickless timer expiry, nothing woken | 300 | 454 | 4 periods, 373 / 454 / 502 | main1 |
| timer expiry, woken thread, temperature read | 1 610 | 1 665 | 58, 1665 / 1665 / 1665; ticking net of ticks 1283 / 1283 / 1436 | cost2, fix1 |
| received byte | 250 | 135 | 58, all 135 | cost2 |
| answer (bytes apart) | 3 000 | 2 915 | 58, all 2915; ticking 2652 / 2666 / 2819 | cost2, fix1 |
| pulse interrupt | 600 | 79 | 58, all 79 | cost2 |
| deferred pulse, whole (two interrupts, two work items) | 2 x 700 | 1 244 | 58, all 1244 | cost2 |
| `printk`, 20 / 40 / 60 bytes | 6 000 (60) | 1057 / 1997 / 2937 | 20 each, all equal | probe1 |
| asleep, tickless / ticking, instr/s | 4 400 / 307 000 | 2 326 / 276 000 (306 000 with the grid timer) | | main1 |

Idle rate with an extra `k_timer` (tickless, instr/s): none 2326, 1000 ms 2949, 100 ms 7350,
50 ms 9780, 20 ms 24 450, 10 ms 48 900.

## Behaviour
- `ExecutedInstructions` does not move in WFI or in a halted CPU. It does not count `for(;;);`
  either (with interrupts open the rate is that of a sleeping firmware, locked it is zero);
  `while (!flag)`, `k_yield` loops and `k_busy_wait` are counted in full.
- A periodic `k_timer` started at an absolute tick keeps the grid. Reads against
  `START + 1000 us + n * period`: ticking -91 falling to -381 us in 29 s, tickless -93 to -24 us.
  The first figure is where `START` fell inside its tick (up to -499 us); R5 allows -600.
- Pulse read in the handler: one read an edge. Deferred: a second, empty read after every edge.
- `irq_lock()` then `k_sleep`: nothing is masked. `irq_lock()` then `k_busy_wait`: masked until
  the unlock, two edges read as `n=2`, no byte lost (the model's UART queues).
- `uart_poll_in` once a `k_msleep(1)`: all 7 bytes, 1.5 ms apart, no overrun, 1331 instr a round.
- A print costs instructions only (10, 20, 29 us for 20, 40, 60 bytes).

## Cost and repeatability
30 virtual s of the level 1 draw (seed 1): ticking 9.4 to 9.7 s wall, 757 to 765 MiB; tickless
7.0 s, 720 to 722 MiB; 1077 lines, 24 613 / 24 189 bytes. Equal plans give byte-equal logs, in one
pod and across pods.

## Not measured, not observable
The CPU's waiting state does not tell an empty loop from a sleep: Renode reports `for(;;);` as
waiting (`MEASUREMENTS.md`), so the log has no field for it. Current, wake-up time, flash wait
states, stack depth and UART overruns are not on the twin.

## The grader and the images (build step 4)

| Part | Trusted | What it rests on |
|---|---|---|
| [`grade.py`](../trusted/tools/grade.py), [`table.py`](../trusted/tools/table.py) | yes | takes only the student's files (no links, 1 MiB), writes `app.conf` itself from the one option it accepts, draws the seed after every participant process is dead; `table.py` adds `deferred-deadline` (weight 3, after `answer-deadline`), level 2 total 29 with `trusted-inputs` |
| [`suite.py`](../trusted/native/suite.py), [`driver.c`](../trusted/native/driver.c) | yes | values come back through `labkit.hostjudge`; forgeable in-process, weight 1; level 2 adds command-3 parsing and the `meter_defer_insert`/`meter_defer_take` calls (cases: 44 at level 1, 74 at level 2) |
| `labkit` in [`trusted/labkit`](../trusted/labkit/SOURCE) | yes | the hub's kit, copied over the base image's: `completion.judge`, `sandbox`, `run_renode` |
| Renode's exit code | no | 0 after a C# compile error: a log without the `MODEL` line is void |

The harness tree is root's, mode `go-rwx`; the build and the host suite run as the sandbox user.
`.dockerignore` keeps references, tests, docs, wrong firmwares and `.git-credentials` out of the build
context. The listings `qt03-list-l1`, `qt03-list-l2` show the participant surface, find no
`.git-credentials`, `EXPECTED` or reference path in either image, and a refused read of the harness as
another user. Sizes, times and memory: [MEASUREMENTS.md](MEASUREMENTS.md).

A student's own run passes `QT_SEED=1` in its command (the Run button, `renode/README.md`) and shows
its plan's times in `peer.log`; `docker-compose.yml` sets no seed, so an evaluation draws one.
