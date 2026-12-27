# TimeCage: the trusted side

[`OvenBench.cs`](../trusted/renode/OvenBench.cs) is a memory-mapped model at `0x50000000` with its
command interrupt on NVIC line 62. It reads a plan file written by
[`gen_plan.py`](../trusted/tools/gen_plan.py) from `cage.draw` of [`trusted/model/cage.py`](../trusted/model/cage.py) (the copy of record), publishes,
checks and records. It draws and releases nothing. The scenario has **one machine**: rule 12 of the
scenario contract (late timers on non-last machines) does not apply, and the quantum is left alone.
Rule 13 (GPIO interrupt inputs) does not apply either: the command comes on NVIC line 62 and there is
no GPIO interrupt input.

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
| 7C | W | `MARK`: a time mark, only in a plan with `marks 1` (measurement) |

The token is `H(key, job, n, step)` (`cage.token`) in bits 0..28. A release with a `spin j n k` line
in the plan never completes: the token of its step k carries bit 29. Bit 31: release complete. Bit 30: read `BUS_WAIT` first. Bit 29: this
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

## Measured constants (virtual us; tc02, `~/lab-runs/tc02/`; `cage.py` uses them)

Step (1000 iterations) 50..56, median 50; switch to a woken thread 4..6; pre-emption extra 10..26;
tick to the woken top job 5..9; last `S` to a report 0..1; first register read 114..123 after reset;
kernel clock 10 000..10 215 ppb fast; `k_sleep` inside a step 500..999 past the asked end; `CMD` to the
handler 0. A 20 s run takes 11 s wall and 0.8 GiB, with or without the log; two pods with one seed give
identical logs. tc02 saw a stamp one step early next to a 100 us quantum edge (12 of 16 603 intervals
of one seed), so two `S` lines may carry one time.

## A step that never returns

[Probes](../trusted/smoke/probes) (400 cuts a row, budgets 61, 65, 70): four mechanisms cut and create
the thread again. Steps past the budget, min..max (typed lines): tick charged to the interrupted thread
plus one tick -2..+17 (37; without that tick it cuts up to 11 steps early); runtime statistics at each
tick -2..+8 (43); one-shot timer with switch hooks plus one tick -1..+18 (53); one-shot timer corrected
by statistics -1..+8 (44). A thread cannot be created in the timer handler (Zephyr asserts), and
`prj.conf` is harness-owned, so the harness must enable the options a mechanism needs.

## The plan and the grid

The plan is text: `TCPLAN 1`, `level N` (for the validator), `key`, `step_us`, `step_iters`, `end_us`,
`window K ticks`, `table` (periods, deadlines, budgets, emergency periods, critical job), `need j ...`,
`over j n steps`, `spin j n k` (level 3), `block j n us`, `cmd t mode`, `END`. The given `cage_start`
([reference](../reference/firmware-l1/src/cage.c)) waits for a tick, writes `START` and returns the
tick two ticks later, so the grid origin is the `START` time plus 1000 us.

## The validator

[`validate.py`](../trusted/tools/validate.py) `oven.log plan.txt` gives one JSON: each check `pass`,
`fail` or `void`, and the worst measures. It is `cage.parse_log` + `cage.evaluate`, no second
implementation. Void: no `MODEL`, `TABLE` or `END`, `CMD` lines that differ from the plan's, or a line
that cannot be read. It sees the log only: Renode's exit code and the script's end belong to the
caller's `run-completes`. 0.15 s on a 214 000-line log.

Trusted: the validator, the plan, the model. From the participant: only the accesses listed above.
The [host suite](../trusted/native/suite.py) runs the pure functions; its driver holds no expected
value. It needs a `labkit` with `hostjudge`, which the base image does not have.

## Level 1 reference on the twin (tc04, seeds 1..20, `~/lab-runs/tc04/p3`)

All checks pass. Worst: early 199 us (limit 400), idle while due 5 us (500), release 0 grid to first
step 10 us (500), completion over deadline 0.681 (1.0), lower steps 0 (1). No step line was stamped a
step early in 3.9 million intervals (the host model assumes 1 in 1000). Level 3's kernel options (runs
`tc04-p4`, seeds 1 and 2) leave the step at 50 us and raise the median extra of a pre-emption from 12
to 15 us; the worst values above move by 2 us or less.

## Running

`trusted/tools/stage.sh DIR` makes the upload (`trusted/` and `reference/`);
[`run_cluster.sh`](../trusted/tools/run_cluster.sh) builds and flies a list of runs in one pod, and
[`proof_l1.py`](../trusted/tools/proof_l1.py) makes the table over level 1 runs:

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware DIR --firmware-path /work/p \
  --cpu 2 --mem 2Gi --collect /workspace/output --id <id> --out ~/lab-runs/<id> \
  --cmd 'bash /work/p/trusted/tools/run_cluster.sh l1-s1,ref,1,1,20,1,1000'
python3 trusted/tools/proof_l1.py ~/lab-runs/<id>/output/output/l1-s*
pytest tests trusted/model
```
