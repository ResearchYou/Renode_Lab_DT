# MeterLink: what is trusted (build step 1, first half)

The grader judges with `link.evaluate` from `reader.log` and the plan. The console is not graded.
This is the world the smoke firmware was flown against in `lk02-*` and `lk03-*`; the reference
is a later task.

## What the grader trusts
| Trusted | Why the participant cannot shape it |
|---|---|
| the workflow's harness files `src/main.c`, `src/ml_io.c`, `include/meterlink.h`, `prj.conf`, the overlay, `CMakeLists.txt` | harness-owned, replaced before the build (SPEC section 7) |
| `reader.log` | written by `ReaderPeer.cs` from its own side; the firmware has no way to write it |
| the plan and the register table | drawn and written before the pod, read only by `ReaderPeer.cs` |
| the model finish line | `ML_PEER_FINISHED` in `renode.log`; Renode exits 0 after a C# compile error, so a run without it or without the first log line (`100000 STAMP`) did not happen |

The participant writes `src/ml_frame.c` and `src/meterlink.c` (stubs build and sleep). Never
shipped: `trusted/` and `tests/`. `trusted/model/link.py` is a byte copy of the hub's
`factory/plans/meterlink/link.py` at commit `53bc15c0`, sha256 in
`tests/test_model_copy.py`, changed only by copying (SPEC deltas: `SPEC-DELTA-lk02.md`).

## `ReaderPeer.cs`

`ReaderPeer` is `link.py`'s `Sim`: the handheld reader of SPEC section 2. It plays the plan
drawn by `link.draw(level, seed)` (`trusted/tools/gen_plan.py`): steps (`connect`, `read`,
`noise`, `dup`, `disconnect`, `probe`) start their drawn `gap` after the step before is done
(accepted connect/disconnect, refused probe, read whole and acknowledged, or the step's
limit), never later than the plan's fixed end. It injects the planned faults (`lose_i = k`,
`lose_ack = n`, `rnr = n` with its 0.5..0.9 s ready, `mute` at the first acknowledgement), holds
its acknowledgement 40..60 ms after the first information frame not yet acknowledged and
acknowledges in order only, sends the second part of a split request 30 ms after the meter's
acknowledgement (or 200 ms without), repeats its last request byte for byte for `dup`, and
sends the three noise frames. It never sees the firmware's timing decisions.

The **register table** is a function of `(seed, register, serial, length)` where serial and
length come from the reader's latest request for that register in the plan (`serial 0`, length
4 before any request). `gen_plan.py` writes those bytes (from `link.value`) into the plan's
`value` lines; `ReaderPeer.cs` answers only from that table, so values are bit-identical to the
model's and are different on a second read and on a repeated request. The firmware cannot see
the seed, the plan or the future, and cannot write the log.

### Registers (`0x50000000`, byte offsets; also in `include/meterlink.h`'s harness)
The firmware shares the address space, so it can touch these without `ml_io.c`. None is an
answer.

| Offset | Access | Gives or does | Why it is not an answer |
|---|---|---|---|
| `0x000` | read | the meter's own address | told by `ml_address`; the reader's plan address |
| `0x004` | write | ask for a register: the model logs `READ <reg:04x> <serial> <len>` and latches the value of the reader's latest request for that register (default `0, 4`) | asking is what a correct meter does when the request is whole; `READ` is logged only by this access |
| `0x008` | read | bit 31 ready, bits 15..0 length of the value just asked for | length of the latch, not of the plan |
| `0x100 + 4*i` | read | bytes `4*i .. 4*i+3` of the latched value, little end first; 225 word reads for 900 bytes | the bytes are already in `link.value`'s table; reading them is what `ml_reg_read` does |

`ml_io.c`'s `ml_reg_read(reg, out, max)` does exactly: one write to `0x004`, one read of
`0x008`, then `ceil(min(len, max) / 4)` word reads of the window, and returns the copied
length. Other writes are ignored; reads outside the window return 0. A value for a register
never named in the plan is four zero bytes (not judged; the reference asks only for the
request's register).

### The log
One record a line, `<t_us> ...` in virtual time (the reader synchronises the CPU clock before
stamping; a model byte takes 260 us, at the end of which it is logged `TX` and handed to the
UART):

| Line | When | Example |
|---|---|---|
| `TX <hex>` | a reader byte | `384860 TX 7e` |
| `RX <hex>` | a firmware byte, when the UART hands it over | `386695 RX 7e` |
| `EV step <i> <kind>` | each step starts | `384600 EV step 0 connect` |
| `EV dropped` | after the lost information frame's bytes | `665732 EV dropped` |
| `EV lostack` / `EV busy` / `EV mute` | the acknowledgement faults | `5515346 EV lostack`, `1413033 EV busy`, `7360433 EV mute` |
| `READ <reg:04x> <serial> <len>` | the firmware asked a register | `550468 READ 127e 1 7` |
| `STAMP` | every 100 ms by the reader's own clock | `100000 STAMP` |
| `END` | at the plan's end, after other events at that instant | `7900000 END` |

The first examples are `lk02-smoke1c`; the four fault lines are `lk02-matrixA2`. `link.parse`
reads all of them. A run without `ML_PEER_FINISHED`, the first `STAMP` or `END` is void (a cut
before `END`, or with a half last line, is void).

## The harness and the smoke firmware

`firmware/src/ml_io.c` owns USART2 with its receive interrupt (a 512-byte message queue;
`ml_byte_get(b, wait_us)` blocks up to `wait_us`, `0` polls), the 2 kHz fixed tick, the cycle
clock and the `0x50000000` registers. `main.c` starts `ml_run()` in its own 8 KiB thread;
`src/ml_frame.c` and `src/meterlink.c` are the student's stubs.

`trusted/smoke/smoke/` is the step 1 smoke firmware: `ml_frame.c` (codec: CRC-16/X-25,
stuffing, receiver) and `meterlink.c` (the policy of `link.py`'s `Node`, both levels). Its five
switches (SPEC section 6) are `stop_and_wait`, `rnr_as_rr`, `resend_oldest`, `t1_50ms`,
`idle_from_connect`; with none it follows R1..R15 and is predicted to pass every check at both
levels. It is not the reference.

## Host suite

`firmware/tests/test_frame.c` holds the worked examples of SPEC section 7 as five named cases,
one per pure function of `src/ml_frame.c` (`ml_fcs`, `ml_build`, `ml_rx_byte`, `ml_may_send`,
`ml_acked`). `firmware/tests/run.sh` compiles `src/ml_frame.c` with the host compiler (using
the `zephyr/kernel.h` shim under `firmware/tests/shim/`) and prints `ok name` or
`FAIL name (example): expected …, got …` for each case, a count line, and exits 0 only if all pass; it is
what a participant runs before a twin run. `tests/test_host_vectors.py` reads every constant
out of `test_frame.c` and recomputes it from `trusted/model/link.py`, so a case cannot
disagree with the model. Inside a pod, `trusted/tools/host_suite.sh stub|smoke [-D...]` runs
the suite against a named codec.

## Measured in this task

| What | Value | Run |
|---|---|---|
| plain smoke, level 1 seed 1 | wall 6.50 s, processor 10.61 s (user 9.36 + sys 1.25), Renode maxrss 705136 kB | `lk02-matrixA2` `l1s1-plain` |
| plain smoke, level 2 seed 1 | wall 13.73 s, processor 25.13 s (user 21.47 + sys 3.66), Renode maxrss 834104 kB | `lk02-matrixA2` `l2s1-plain` |
| the first risk (SPEC section 9) | serves: 37 runs, every check set equal on twin and model; the table is in `~/lab-reports/20261226/lk02.md` | `lk02-matrixA2`, `lk02-matrixB2`, `lk02-smoke1c` |
| same seed twice in one pod | `cmp` equal for `reader.log` at both levels | `lk02-matrixA2` |
| M1 firmware burst, 300 then 1000 bytes in one `ml_send` | all in order; 75 us and 250 us first to last; largest neighbour gap 1 us | `lk03-m1` `m1-burst` |
| M2 1000 flood frames during 4x64-byte firmware bursts | 1000 of 1000 good frames counted, lost 0 (neither queue nor UART) | `lk03-m2m3` `m2-flood` |
| M3 `ml_reg_read` + `ml_fcs`, 4 / 64 / 900 bytes, READ to first RX | 1 / 6 / 81 us without check; 3 / 41 / 569 us with check; 900 with check leaves 99.43 % of 100000 us | `lk03-m2m3` `m3-reads` |
| M4 plain smoke 10 runs a level, min / median / max | L1 wall 6.01/6.34/6.49 s, proc 9.97/10.50/10.72 s, maxrss 699928/706946/749372 kB; L2 wall 12.04/12.56/12.93 s, proc 21.88/22.98/23.74 s, maxrss 774236/779558/787388 kB | `lk03-m4` |
| M4 never-sleeping probe (`ml_byte_get(b, 0)` poll), L2 s1 | wall 84.99 s, proc 162.72 s (user 147.30 + sys 15.42), maxrss 1677000 kB | `lk03-spin` |
| M5 step time / plan limit, 20 plain runs | steps that can finish early: nearest 25.6 % (`l2s2` step 15 read); `noise`, `dup` and the L2 mute read run to limit by design | `lk03-m4` |
| M6 same binary across pods | `cmp` equal L1 s1 and L2 s1 (`k8s-worker2` vs `k8s-worker1`); also equal to lk02 after the `flood` edit | `lk03-m4`, `lk03-m2m3` |
| M7 register never named in the plan | `ReaderPeer.cs` answers four zero bytes; `link.Sim` returns `value(seed, reg, 0, 4)`; no check fails except a `READ` in `dup` (`once`) | `docs/SPEC-DELTA-lk03.md` |

`ml_reg_read` of 900 bytes is 2 + 225 model register accesses (write `0x004`, read `0x008`,
225 word reads); each is a callback in `ReaderPeer.cs`.

## Running it

```bash
bash trusted/tools/stage.sh STAGE          # firmware, reader, tools, smoke, link.py, plans
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0 --firmware STAGE \
  --firmware-path /work/p --collect /workspace/output --id lk03-NAME --out OUT --cpu 2 --mem 3Gi \
  --cmd 'cd /work/p && bash trusted/tools/run_cluster.sh l1s1-plain:l1s1:120:smoke:'
python -B trusted/tools/judge.py OUT/output/output/l1s1-plain/reader.log \
  --plan OUT/output/output/l1s1-plain/plan.json --variant reference --show
python -B -m pytest -q tests
```

## The grader
`trusted/tools/grade.py` builds the participant's tree (with `given/` restored) and runs the
host suite in a `Sandbox`, as a user of the run's own (a uid of 20000 to 59999, `labkit.sandbox.own_uid`), checks the manifest, draws the seed, writes the plan with
`link.draw`, flies Renode, judges the ending with `labkit.completion` and the log with
`judge.judge` through `trusted/tools/checks.py`, and writes `results.json`. `ML_FIRMWARE`, `ML_OUT`,
`ML_LEVEL`, `ML_SEED`, `ML_RUN_ANYWAY=1`, `ML_WALL_LIMIT_S` are its environment. The `Sandbox` refuses
to start while that user can read the harness: in a pod, `chmod -R go-rwx /work/p/trusted` first.

## The image (lk07)

`docker/Dockerfile` starts from `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0`, one `ARG LEVEL`, and puts the harness root-only under `/workspace/harness` (`chmod -R go-rwx harness`): `tools/`, `model/`, `native/`, `renode/ReaderPeer.cs`, `level/LEVEL`, the chosen level's `level/` files, and `given/` (the harness-owned firmware sources with `src/ml_frame.c`, `src/meterlink.c` and `tests/` removed, rebuilt in the build from `firmware/`). The image holds the chosen level's starter at `/workspace/firmware` and `/workspace/firmware_seed` (level 2 overlays `levels/2/firmware/` on `firmware/`), its statement at `/workspace/problem_seed/problem.md`, `renode/README.md` and `scripts/entrypoint.sh` (`exec python3 -P /workspace/harness/tools/grade.py` as root), and `grade.py` names `ML_HUB=/workspace/harness/model` so `judge.py`/`gen_plan.py` find `link.py` in the image. `.dockerignore` keeps `reference/`, `tests/`, `docs/`, `trusted/smoke/` and `.git-credentials` out of the build context; the listings in `lk07-final-l1` and `lk07-final-l2` show that the participant's user (61234 at the time) reads nothing under `/workspace/harness`, no `.git-credentials` anywhere, and no `reference/` path under `/workspace`. `CPU_BUDGET_S` is 150 s at level 1 and 280 s at level 2, `WALL_LIMIT_S` 600 s; the budgets are three times the dearest accepted row (`never_sleeps`: 47.516 s and 87.648 s on lk19mx, 47.45 s and 92.245 s measured again on lk20-mx), rounded up to the next 10 s; docs/lk20-prediction.md. `gen_resc.py` and `grade.py` cut each run into ten slices of whole 100 us quanta with a pace mark after each of the first nine carrying `n0`'s executed instructions (`busy=("n0",)`), record `renode_busy`, `renode_busy_last`, `renode_slice_cpu`, `renode_open_cpu` and `renode_slice_busy` in `run`, and place `macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"` after `LoadELF`. No `busy_limit` is passed: a poll is an accepted design (`never_sleeps`). `ReaderPeer.Reset()` is empty (`trusted/renode/ReaderPeer.cs:100`), so the reader keeps its plan, queue, timer, log and partial frame (`Rx`, lines 520-546) across a reset of the meter; the run is judged, not void, and a reset loop is judged by the processor budget. `results.not_shown` is not needed: every run check has a missing-situation failure of its own on the silent row, so none passes without its situation.
