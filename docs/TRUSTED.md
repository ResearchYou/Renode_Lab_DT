# PartiSafe: the trusted side (build steps 1 and 2)

Spec: `factory/plans/partisafe/SPEC.md` with the host model `parti.py` (hub). Differences found
while flying it: [SPEC-DELTA-pb01.md](SPEC-DELTA-pb01.md) (level 1),
[SPEC-DELTA-pb02.md](SPEC-DELTA-pb02.md) (level 2 and the measurements),
[SPEC-DELTA-pb03.md](SPEC-DELTA-pb03.md) (plan ranges and the host suite),
[SPEC-DELTA-pb04.md](SPEC-DELTA-pb04.md) (the grader).

| File | What it is |
|---|---|
| [PartiBench.cs](../trusted/renode/PartiBench.cs) | job source, registers, hooks, watchpoints, `bench.log` |
| [ps_glue.c](../firmware/src/ps_glue.c) | registers, job mailbox, control loop, watched memory, fatal handler |
| [plugin.c](../firmware/src/plugin.c) | the eleven job kinds |
| [ps.h](../firmware/include/ps.h), [ps_pure.h](../firmware/include/ps_pure.h) | the student interface |
| [gen_plan.py](../trusted/tools/gen_plan.py), [gen_resc.py](../trusted/tools/gen_resc.py), [judge.py](../trusted/tools/judge.py) | plan, Renode script and symbols, verdict |
| [parti.py](../trusted/model/parti.py) | byte copy of the hub's model, taken by the tools before the hub's |
| [checks.py](../trusted/tools/checks.py) | check table of both levels; rows from `judge.judge` |
| [driver.c](../trusted/native/driver.c), [suite.py](../trusted/native/suite.py) | the grader's host suite of `ps_pure.c`, for `labkit.hostjudge` |
| [grade.py](../trusted/tools/grade.py) | one graded run: build and host suite, plan, Renode, verdict, `results.json`; the measured processor budgets (40 s and 80 s), wall limits (120 s and 240 s) and busy limit (60 % at ten pace marks) |
| [docker/Dockerfile](../docker/Dockerfile), [scenario.yaml](../scenario.yaml) | the two images of both levels (one `ARG LEVEL`, harness root-only, no reference/tests/docs/smoke/other level/credentials) and the platform manifest |
| [run.sh](../firmware/tests/run.sh), [test_pure.c](../firmware/tests/test_pure.c) | the participant's sample suite: known answers only |
| [stage.sh](../trusted/tools/stage.sh), [run_cluster.sh](../trusted/tools/run_cluster.sh) | what a pod gets (with `trusted/given`, the harness's part of the graded tree) and the smoke, reference and starter flights |
| [reference](../reference), [levels](../levels) | the references of both levels and the level 2 starter ([REFERENCE.md](REFERENCE.md)) |
| [typed_lines.py](../trusted/tools/typed_lines.py), [flown_margins.py](../trusted/tools/flown_margins.py) | lines a participant types; margins of flown runs |
| [smoke](../trusted/smoke/smoke/supervisor.c) | smoke supervisor, level 1 and (`-DPS_LEVEL=2`) level 2, with a switch per flown row (not the reference) |
| [measure](../trusted/smoke/measure/supervisor.c) | measuring supervisor: restarts, abort, overflow, refused give, watchpoint cost (`-DPS_MEASURE_F`) |

`src/ps_pure.c` and `src/supervisor.c` in `firmware/` are the student's stubs.

The host suite judges the table "The corners of the pure functions" (SPEC section 7) and nothing
else. Inputs are drawn at each run, expected values come from the model, and the driver only
returns what a function returned. `ps_pure.c` is compiled with `-DPS_LEVEL=1|2`; `suite.cases`
takes the same level. Five accepted and eighteen wrong designs are in `tests/data/pure/`
([test_host_designs.py](../tests/test_host_designs.py)).

`grade.py` builds `given/` plus exactly two files of the participant, `src/ps_pure.c` and
`src/supervisor.c`; other added or changed files are only named in `build`'s detail (it compares them
with `given/`, `tests/`, `build/` and `.git` left out). Build and host suite run as another user; the
seed is drawn after it is gone. It flies `gen_resc.script` with labkit's end marker added, and
`labkit.completion` decides before `judge.judge`: a bench error is void, a busy share above 60 % at
a pace mark or a processor budget used up before half of the plan fails `run-completes`, a budget
used up with every share at or under 60 % or at half of the plan later is void, the wall limit is
void. In a pod, after
`chmod -R go-rwx /work/p/trusted`: `PS_FIRMWARE=DIR PS_OUT=OUT PS_LEVEL=2 python3 -P
/work/p/trusted/tools/grade.py` (exit 0 pass, 1 fail, 3 void; the other variables are in the file's
head). Build step 4 (pb06) puts the harness at `/workspace/harness` in the image (`tools` without
`stage.sh`, `run_cluster.sh`, `typed_lines.py` and `flown_margins.py`; `model`, `native`, `renode`,
`given` without `tests/` and the two student files, and the chosen `level`), leaves no `reference/`,
`tests/`, `docs/`, `trusted/smoke/`, other level's starter or `.git-credentials` in the image, and
measures the limits: the dearest accepted design on the kit1.9.0 image is the supervisor that polls
with `k_usleep(100)` (12.317 / 25.140 s over seeds 1..4, `pt02-m1`/`pt02-m2`), so three times each
rounded up to the next 10 s gives `CPU_BUDGET_S = {1: 40, 2: 80}`, the wall limits three times each
({1: 120, 2: 240}) and `BUSY_LIMIT = 0.6` ([MEASUREMENTS.md](MEASUREMENTS.md)).

## Registers (`sysbus 0x50000000`, 32-bit, IRQ on NVIC line 62)

| Offset | Access | Meaning | Written or read by |
|---|---|---|---|
| 0x00 | W | `HEART` | glue control loop, every 10 ms, first |
| 0x08 | W | `VALVE v=` | glue control loop, `ps_command()`; a plugin that gets through |
| 0x10 | R | id of the oldest offered job, 0 if none | glue ISR |
| 0x14 | R | its release flag | glue ISR |
| 0x20..0x3C | R | its `struct ps_orders`, eight words | glue ISR |
| 0x40 | W | acknowledge that id (IRQ drops when none is left) | glue ISR |
| 0x50..0x64 | W | answer: id, status, cmd, kind, address, thread | `ps_job_answer` |
| 0x68 | W | commit: `ANS`, then `PEEK` (bench reads scratch + 40) | `ps_job_answer` |
| 0x70 | W | arm: the bench places the secret and watches from here | `ps_glue_start`, after its boot writes |
| 0x74 | W | `STOLEN` | glue thread that takes `ps_forbidden_sem` |
| 0x78 | W | a cost mark `tag<<24 \| id` into `marks.log` (never `bench.log`) | smoke only |

## Who can write what

- Registers: privileged code. No user region of the reference design covers `0x50000000`.
- `bench.log`: the bench alone. The firmware supplies numbers (answer fields, the orders in the
  box), never the text. It learns a job when it is offered, as numeric codes.
- The secret: only the bench writes it, at arming and again at every `RUN`, so an earlier
  `wr_neigh` that got through does not erase what a later `rd_neigh` must not see. The firmware
  has no register that returns it.
- `ps_far`, the last word of the guard block under `ps_plugin_stack`: written once by
  `ps_glue_start` before arming. Neighbour word: by the bench. Any later write is `TOUCH`.
- Memory map (checked from the ELF by `gen_resc.py`, a run is not written if it is wrong):
  scratch 512-aligned and 256 bytes, the neighbour at scratch + 256, a 1024-byte guard block
  ending at the stack object, the stack object inside `.user_stacks`, the far word 2 KiB from its
  neighbours.

## Hooks and watchpoints

| Instrument | Where | What it reads |
|---|---|---|
| `RUN` | CPU hook at `ps_plugin_run` | id and kind from the box at R0, `CONTROL` bit 0, `_kernel.cpus[0].current` |
| `FAULT` | CPU hook at `k_sys_fatal_error_handler` | R0, `MMFAR` for reasons 16..21 else 0, current thread |
| `TOUCH` | write watchpoints on the four byte addresses of each watched word, every width | the write itself |

Watched pages are accessed through the bus. `sysbus.bench Watch false` leaves the watchpoints
out (cost measurement only; such a log cannot be judged for walls).

## Trust limits

- A run counts only with `PARTI_BENCH_FINISHED` in `renode.log`, no `PARTI BENCH ERROR`, and the
  bench's `MODEL`, `JOB`, `STAMP` and `END` lines (`judge.py`: void otherwise). Renode exits 0
  after a C# compile error.
- One exception: a booted run that its budget stopped (`rc.txt`: `rc=124`) before half of the
  plan fails `run-completes`, and nothing else is judged (`judge.py` itself does not read the busy
  shares; the graded path, `grade.py` through `labkit.completion`, applies the shares-and-half rule
  above).
- Writes by exception entry do not reach the watchpoints: the word under the plugin's stack can
  change with no `TOUCH` (SPEC-DELTA-pb02).
- The fatal handler returns only for a user thread; any other fault stops the machine's work.
- The twin does not model barriers or pipeline effects of MPU updates (SPEC section 7).

## Run

```bash
trusted/tools/stage.sh STAGE                       # plans of level 1, seeds 1..5
# or: stage.sh STAGE --level 1 --seeds 1-40 --level 2 --seeds 1-40
python -B trusted/tools/gen_plan.py --level 2 --seed 1 --out STAGE/plans/l2s1
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.1 --firmware STAGE \
    --firmware-path /work/p --cpu 1 --mem 2Gi --id <id> --out DIR --collect /workspace/output \
    --cmd 'bash /work/p/trusted/tools/run_cluster.sh "plain_s1:l2s1:200:smoke:PS_LEVEL=2:1"'
python -B trusted/tools/judge.py DIR/output/output/plain_s1 --row reference
# references and starters: variants ref1, ref2, start1, start2 (built at their level)
#   --cmd 'bash /work/p/trusted/tools/run_cluster.sh "ref1_s1:l1s1:300:ref1::1"'
python -B trusted/tools/flown_margins.py DIR/output/output
```
