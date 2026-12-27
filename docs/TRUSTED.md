# TimeCage: the trusted side (build step 1)

[`OvenBench.cs`](../trusted/renode/OvenBench.cs) is a memory-mapped model at `0x50000000` with its
command interrupt on NVIC line 62. It reads a plan file written by
[`gen_plan.py`](../trusted/tools/gen_plan.py) from `cage.draw` of the hub's `cage.py`, publishes,
checks and records. It draws and releases nothing. The scenario has **one machine**: rule 12 of the
scenario contract (late timers on non-last machines) does not apply, and the quantum is left alone.

## Registers (offsets; [`cage.c`](../trusted/smoke/fw/src/cage.c) is the given access layer)

| Offset | Dir | Content |
|---|---|---|
| 00, 04, 08, 0C, 10 | R | `TABLE_SEQ`, `STEP_US`, `WINDOW_K`, `WINDOW_TICKS`, `CRITICAL` |
| 20, 30, 40, 50 (+4j) | R | `PERIOD`, `DEADLINE` (ticks), `BUDGET` (steps), `EMERG` (ticks) |
| 60, 64+4j, 74 | W | `AN_ORDER` (2 bits a place), `AN_R`, `AN_OK` (0 shows the next table) |
| 78 | W | `START` |
| 80, 90, A0 (+4j) | W, W, R | `BEGIN` (release n), `ANSWER`, `TOKEN` |
| B0, C0 (+4j) | W | `OVERRUN`, `MISS` |
| D0, D4 | R, W | `MODE`, `IRQ_ACK` |
| E0+4j | R | `BUS_WAIT`: microseconds this step must sleep |
| F0+4j | W | `SPIN`: one round of a step that never returns |
| F8 | W | `MARK`: a time mark, only in a plan with `marks 1` (measurement) |

The token is `H(key, job, n, step)` ([`chain.py`](../trusted/tools/chain.py); `cage.py` has no chain
of its own) in bits 0..28. Bit 31: release complete. Bit 30: read `BUS_WAIT` first. Bit 29: this
step spins. The flags keep a normal step at one write and one read. The answer is `STEP_ITERS` =
**1000** rounds of `x = (x ^ (x >> 15)) * 0x2C1B3C6D + i`; the model recomputes it.

## Log

`<t_us> <EVENT>` lines as in SPEC section 2, stamped after `SyncTime`. Added: `SPIN j n count first`
(one line for a run of spin rounds, written before the next line of another kind; its time is the
last round's) and `MARK v`. More than 2000 useless accesses or 500 000 lines: `FLOOD`, and only
`END` after it. `END` at the plan's `end_us`; a log without it is truncated. A compile error of the model
leaves Renode at exit code 0: a run whose log does not start with `MODEL` is a failed run.
`stats.txt` (access counts, first access, command times, sample tokens) is not evidence.

**Trusted:** the plan, the table, the key, `MODEL`, `TABLE`, `CMD`, `END`, every time stamp, and that
an `S` line means the step's work was done. **The firmware decides** only which registers it writes
and when: `AN`, `START`, `B`, `OVR`, `MISS`, `BAD`, `X`, `MARK` and the number of `SPIN` rounds.

## Measured constants (virtual us; runs under `~/lab-runs/tc02/`)

| Constant | Assumed | n | min | median | max | Run |
|---|---:|---:|---:|---:|---:|---|
| `STEP_US`, 800 iterations, mix | 50 | 18842 | 40 | 40 | 45 | smoke2 |
| `STEP_US`, 1000 iterations, mix | 50 | 181556 | 50 | 50 | 56 | meas1 |
| `STEP_US`, 1000 iterations, one job | 50 | 20318 | 50 | 50 | 55 | meas1 |
| switch: semaphore give to the woken higher thread | 8 | 200 | 4 | 5 | 6 | wake1 |
| switch: extra time of a pre-emption, both switches | 16 | 67 | 10 | 12 | 26 | wake1 |
| `WAKE_US`: tick interrupt to the woken top job | 5 | 200 | 5 | 6 | 9 | wake1 |
| `REPORT_US`: last `S` to `OVR`/`MISS` | 2 | 338 | 0 | 0 | 1 | wake1 |
| `BOOT_US`: first register read (one ELF each) | 5000 | 3 | 114 | 114 | 123 | meas1 |
| `CLOCK_PPB` (`B` of an absolutely released job, release 0 left out) | 10000 | 2 runs of 555 | 10000 | | 10215 | wake1, meas2 |
| `k_sleep` inside `cage_step`, past the asked end | 0 | 1112 | 500 | 740 | 999 | meas2 |
| `CMD` to the handler's `MODE` read | one quantum | 200 | 0 | 0 | 0 | meas2 |

The `k_sleep` row is `BLOCK` until-to-next-`S` minus the step's 50 us: one tick plus rounding.
An absolute sleep to the tick in progress also waits a tick: release 0 of a job that sleeps to
`t0` starts 494..496 us after `START`, within 4 us of the 500 us idle limit plus one step. Step 3
must decide what `cage_start` returns.

Cost of 20 virtual s (level 2 plan, seed 1): 10.8..11.6 s wall, Renode peak 776..835 MiB, the same
with the model's log off (meas1, meas2). At 416 581 accesses: 11.0 s, 208 291 lines, 4.0 MB;
`cage.parse_log` 0.11 s. Two pods, one seed: identical `oven.log` (meas1, rep1).

**One artefact.** With seed 2, 12 of 16 603 step intervals are 0 then 101 us: a stamp one step early
next to a 100 us quantum edge (meas2 `s2`). Seeds 1 and 3 show none. A validator must allow two
`S` lines of one time.

## A step that never returns

Probes in [`trusted/smoke/probes`](../trusted/smoke/probes): job 1 spins in every release, budget B,
400 releases; a higher job pre-empts every even one and delays the start of every odd one. A round is
the step's work plus one `SPIN` write. Past = real steps + rounds - B, range over B = 65, 70, 61
(probe3, probe4). Every row: 400 of 400 cut, no release missing, none still running after the cut,
the undelayed next release within 1 us of its grid.

| Mechanism | Past B, steps (min..max; medians) | Typed lines |
|---|---|---:|
| A: tick charged to the interrupted thread, abort from a thread or the handler | -11..+7; -7..+2 | 37 |
| A, one more tick | -2..+17; 3..12 | 37 |
| B: runtime statistics at each tick | -2..+8; 3 | 43 (+1 conf) |
| C: one-shot timer stopped and re-armed by switch hooks, one more tick | -1..+18; 8..12 | 53 (+2 conf) |
| C without that tick | -11..+8; -2..+2 | 53 (+2 conf) |
| C2: one-shot timer, rest taken from runtime statistics when it expires | -1..+8; 3..4 | 44 (+1 conf) |

The thread is created again from a thread: in the timer handler Zephyr asserts
`!arch_is_in_isr()`, "Threads may not be created in ISRs" (probe2 `create`). `prj.conf` is
harness-owned, so B, C and C2 exist for a student only if it enables their options.

## Running

`trusted/tools/stage.sh DIR` makes the upload (tree plus the hub's `cage.py`);
[`run_cluster.sh`](../trusted/tools/run_cluster.sh) builds and flies a list of runs in one pod:

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware DIR --firmware-path /work/p \
  --cpu 2 --mem 3Gi --collect /workspace/output --id <id> --out ~/lab-runs/<id> \
  --cmd 'bash /work/p/trusted/tools/run_cluster.sh "l2,rel,1,2,20,1,1000"'
pytest tests
```
