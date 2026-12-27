# TimeCage: the trusted side

[`OvenBench.cs`](../trusted/renode/OvenBench.cs) is a memory-mapped model at `0x50000000` with its
command interrupt on NVIC line 62. It reads a plan written by
[`gen_plan.py`](../trusted/tools/gen_plan.py) from `cage.draw` of
[`cage.py`](../trusted/model/cage.py) (the copy of record), publishes, checks and records; it draws and
releases nothing. One machine, so rules 12 and 13 of the scenario contract do not apply.

## Registers ([`cage.c`](../reference/firmware-l1/src/cage.c) is the given access layer)

| Offset | Dir | Content |
|---|---|---|
| 00, 04, 08, 0C, 10 | R | `TABLE_SEQ`, `STEP_US`, `WINDOW_K`, `WINDOW_TICKS`, `CRITICAL` |
| 20, 30, 40, 50 (+4j) | R | `PERIOD`, `DEADLINE` (ticks), `BUDGET` (steps), `EMERG` (ticks) |
| 60, 64+4j, 74, 78 | W | `AN_ORDER`, `AN_R`, `AN_OK` (0 shows the next table), `START` |
| 80, 90, A0 (+4j) | W, W, R | `BEGIN` (release n), `ANSWER`, `TOKEN` |
| B0, C0 (+4j) | W | `OVERRUN`, `MISS` |
| D0, D4 | R, W | `MODE`, `IRQ_ACK` |
| E0+4j, F0+4j | R, W | `BUS_WAIT` (us this step must sleep), `SPIN` (a round of a stuck step) |
| 7C | W | `MARK`, only in a plan with `marks 1` (measurement) |

The token is `H(key, job, n, step)` (`cage.token`) in bits 0..28; bit 31: release complete; bit 30:
read `BUS_WAIT` first; bit 29: this step never returns (a `spin j n k` line of the plan). The answer is
1000 rounds of `x = (x ^ (x >> 15)) * 0x2C1B3C6D + i`, which the model recomputes.

## Log and trust

`<t_us> <EVENT>` lines (SPEC section 2), stamped after `SyncTime`; `SPIN j n count first` is one line
for a run of rounds. Over 2000 useless accesses or 500 000 lines: `FLOOD`, then only `END`
(written directly: until tc10 the line limit recursed and crashed Renode, a void). Pending `SPIN` rounds are written
before the next `BEGIN` of the job, so a round is charged to its own release. A log
without `END` is truncated; a run whose log does not start with `MODEL` failed (a compile error of the
model leaves Renode at exit code 0).

**Trusted:** plan, table, key, `MODEL`, `TABLE`, `CMD`, `END`, every time stamp, and that an `S` line
means the step's work was done. **The firmware decides** only which registers it writes and when.

## The validator, the references, running

[`validate.py`](../trusted/tools/validate.py) `oven.log plan.txt` is `cage.parse_log` +
`cage.evaluate`: each check `pass`, `fail` or `void` and the worst measures. `run-completes` still
needs Renode's exit code and the script's end from the caller. The
[host suite](../trusted/native/suite.py) needs a `labkit` with `hostjudge` (the base image's is older).

`reference/firmware-l1..l3` share the harness files; `reference/alternatives-l3` holds whole level 3
schedulers; [`trusted/mutations`](../trusted/mutations/EXPECTED) the faults, as patches on each level's reference. [`trusted/smoke/tc06`](../trusted/smoke/tc06) is the diagnostic that records
what the runtime statistics charge (run as `l3:diag`; `analyze.py`, `q3.py`).
[`trusted/kernel/usage_isr_trap.patch`](../trusted/kernel/usage_isr_trap.patch) is **trusted input of every
TimeCage firmware build** (references, alternatives, mutants, starters, the image): a patch of Zephyr 4.4.1's
`kernel/usage.c` that prints one line and halts when the runtime statistics are read from an interrupt. Why:
such a read can land inside a context switch and add the whole cycle counter to the running thread (below), so
without the patch that design fails on one run in 23 with no explanation; with it, on every run, with

    TIMECAGE: thread runtime statistics read from an interrupt, which corrupts them; read them from a thread. Stopped.

[`trusted/kernel/thread_create_isr_trap.patch`](../trusted/kernel/thread_create_isr_trap.patch) is the second trap,
trusted input of the same builds: `k_thread_create` called in an interrupt prints one line and halts. Why: Zephyr
4.4.1 forbids it, `kernel/thread.c:791`: `__ASSERT(!arch_is_in_isr(), "Threads may not be created in ISRs");`
(run `tc11-zsrc`), but the assertion exists only in builds with `CONFIG_ASSERT`, and `prj.conf` stays without it
(it would move every timing). Without the patch the design works on the twin (tc10:
`created_in_the_interrupt_handler` passed every check); with it the firmware stops at its first re-creation, with

    TIMECAGE: thread created in an interrupt handler, which the kernel does not allow; create it from a thread. Stopped.

`run_cluster.sh` patches the tree for each build and restores it (`KERNEL_NOT_RESTORED` is fatal); the suffix
`nokernelpatch` builds unpatched, for comparison only.
[`trusted/smoke/tc07`](../trusted/smoke/tc07) holds the scripts of tc07's numbers.
[`stage.sh`](../trusted/tools/stage.sh) `DIR` makes the upload,
[`run_cluster.sh`](../trusted/tools/run_cluster.sh) flies a list of runs in one pod and
[`proof.py`](../trusted/tools/proof.py) makes the tables. Numbers: [MEASUREMENTS](MEASUREMENTS.md).

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware DIR --firmware-path /work/p \
  --cpu 2 --mem 2Gi --collect /workspace/output --id <id> --out ~/lab-runs/<id> \
  --cmd 'bash /work/p/trusted/tools/run_cluster.sh l3-s1,l3,1,3,20,1,1000'
python3 trusted/tools/proof.py ~/lab-runs/<id>/output/output/l3-s*
pytest tests trusted/model
```

## The grader and the image

[`grade.py`](../trusted/tools/grade.py) trusts, and nothing else decides a check by: the model's log `oven.log` and
the plan it was given; `cage.parse_log` and `cage.evaluate`; Renode's exit code, the script's end marker
(`labkit.resc.end_marker`) and the processor seconds of the run (`run_renode`, a budget per level of 3 times the
reference's worst, because they are not independent of the node's load); the raw values of the host suite
(`labkit.hostjudge`); its own comparison of the trusted files. The console is shown and quoted, never judged.

From the participant only `src/sched.c` and `src/sched_pure.c` are taken (regular files up to 1 MiB, no link in the
path). Root's harness holds the given files of the level, the model, `cage.py`, the suite, the kernel patch; the
sandbox user cannot open it. The image's Zephyr tree is patched with the kernel patch when the image is built
(`git apply --check` first). Seeds are drawn after the participant's processes are dead.

`mode-return` also fails when the plan owes the emergency table and the firmware never ran a release on it.

The validator's reason texts are an optional output of `cage.evaluate`; they move no verdict
([`test_reasons.py`](../tests/test_reasons.py): every reference, mutant and alternative on 12 seeds).
