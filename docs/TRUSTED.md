# StackWatch: the trusted side (build step 1)

Bench [`trusted/renode/PumpBench.cs`](../trusted/renode/PumpBench.cs), one STM32F4, `sysbus
0x50000000`, lines `JobIrq` 61, `FaultIrq` 62, `AckIrq` 63. The model
[`trusted/model/watch.py`](../trusted/model/watch.py) draws the stimuli and holds the validator;
plans: [`gen_plan.py`](../trusted/tools/gen_plan.py); a flown run is judged by
[`judge.py`](../trusted/tools/judge.py), a level's seeds by [`proof.py`](../trusted/tools/proof.py),
variants against the model by [`rows.py`](../trusted/tools/rows.py). Harness firmware: `firmware/`
(all of it but `src/watch.c`, `src/watch_pure.c`); references: `reference/`. Smoke firmware and variants:
`trusted/smoke/`; wrong firmwares and their expected rows: `trusted/mutations/`. Differences from the spec: [`SPEC-DELTA-sw06.md`](SPEC-DELTA-sw06.md);
numbers: [`MEASUREMENTS.md`](MEASUREMENTS.md).

## Run it

```bash
trusted/tools/stage.sh DIR          # only firmware/, trusted/, plans/ (the tree holds a credential file)
cd DIR && lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p \
  --id ID --out OUT --cpu 2 --mem 3Gi --collect /workspace/output \
  --cmd "bash /work/p/trusted/tools/run_cluster.sh 's1,l2_s1,90,,,reference/firmware-l2/src'"
python3 trusted/tools/judge.py OUT/output/output/s1       # exit 0 pass, 1 fail, 3 void
python3 trusted/tools/proof.py OUT/output/output --level 2
PYTHONPATH=<hub>/factory/kit python -m pytest trusted/model tests
bash firmware/tests/run.sh          # the student's pure functions, gcc
python trusted/model/watch.py --runs 300 --jobs 2
```

Renode exits 0 after a C# compile error: a run without `MODEL` is a failed run.

## What the grader trusts (sw05)

[`grade.py`](../trusted/tools/grade.py) trusts: the image's own copy of every file but the two it
takes; `bench.log` and the store dumps, which only the bench writes; the plan it draws after every
process of the participant is dead; the ELF's symbols only after it has refused a build in which a
harness name is defined twice; labkit of the hub (`trusted/labkit/SOURCE`) for the sandbox, the
host suite, the run's limits and the report. It does not trust the console, the participant's
files by name (links are refused) or the host suite beyond one point.

## Registers

| Offset | Dir | What |
|---|---|---|
| `0x000..0x1FC` | R/W | store, 128 words, kept over reset; a write takes 500 us, one while busy is dropped |
| `0x200` / `0x204` | R / W | store busy / pump |
| `0x208` / `0x20C` | W | report byte / deep job's level |
| `0x214` | W | the harness: a dying job's body starts (its worker, 1..3) |
| `0x210` | R | workers with a dispatched job (reading clears, lowers line 61) |
| `0x220 + 0x10 w` | R | job of worker w: kind, id, argument. **Each answers once a dispatch** |
| `0x300` | R | the interrupt fault's pointer, once |
| `0x308` | R | acknowledgement taken (lowers line 63) |
| `0x400 + 4 tag` | W | mark, logged only in a plan with `marks 1` (probes) |

The firmware can reach every register (no MPU region guards them). It can turn the pump, write the
store, send report bytes, write `DEPTH` lines and reset itself. It can read `WHO` or a job before
the harness does; the harness then gets 0, the fault does not happen and the second read is logged
`REREAD`. It cannot write `bench.log` or the dumps.

## sw04: the harness and the bench

- **Pads** (`jobs.c`): `stacks` is one array of six; worker w runs on element 2w+1 and element 2w is
  its pad. The linker puts `_kernel` below `stacks[0]`, worker 1's pad (`sw04-a1`, `nm`). The
  harness's recursion writes at most **68 bytes** below a stack's bottom before the sentinel ends it
  (30 overflows, 10 a worker, `sw04-a1`); a pad is 1024 bytes.
- **Silent job** (kind 6): a healthy stretch of `arg` us, `irq_lock()`, `wfi` for ever.
- **`BODY`**: written by the harness after `sw_job_begin` for every job that will die. At level 2 the
  validator counts that job's deadlines from it (at most 5 ms after `INJECT`, else from `INJECT`).
- **Store writes** (`watch_io.c`): the workers are time sliced (20 ms), and a write while the store is
  busy is dropped. `sw_store_write` reads busy and starts the program under `irq_lock`, so two
  writers (threads or handlers) cannot interleave; it takes no mutex.
- **`PumpBench.cs`**, every changed line: `Life.Stretch` and the plan key `stretch` (the silent job's
  healthy stretch); `case "silent"` (dispatches kind 6 with it); offset `0x214` (logs `BODY`);
  `RecordWords` and the cut condition: only writes to the ring's 36 words count towards a cut, so a
  mark's write never moves it; after the cut every write is dropped.
- The bench can be written to by the firmware at `0x214` as at `DEPTH`; a forged `BODY` moves a
  deadline by 5 ms at most.

## Log and dumps

`bench.log`: `<t_us> <kind> ...`, time of the CPU synced before every stamp. `store.txt`: one line of
128 hex words a life, taken in `Reset()` before the next boot. A reset the firmware asked for writes
`SELFRESET` and no dump: the life goes on and its second report lands in it.

| Kind | Example (run) | Read by `watch.evaluate` |
|---|---|---|
| `MODEL` | `0 MODEL stackwatch 1 level=2 k=4 w_us=167473` (load3) | yes |
| `BOOT` / `RESET` | `0 BOOT 0` / `391500 RESET 0` (load3) | yes |
| `INJECT` | `20000 INJECT 1 kind=panic job=1 code=77 pc_lo=8002fe8 pc_hi=8002ffa lr_lo=80004d4 lr_hi=80004ec` (sup, peek1) | yes |
| `BODY` | `<t> BODY 3 2` | yes (level 2) |
| `PUMP` | `168 PUMP 0` | yes |
| `FRAME` | `166 FRAME 5a` | yes |
| `DEPTH` | `2094578 DEPTH 6 0` | yes |
| `ACK` | `416541 ACK 1` | yes |
| `CUT` | `1708197 CUT 4 words=6` | yes |
| `END` | `2707300 END lives=8` | yes |
| `STORE` | `224179 STORE 0 53574154` | yes: the store at a self reset; `margins_of()` |
| `STAMP` | `100000 STAMP` (every 100 ms) | no (`labkit.completion`) |
| `QUIET` | `392500 QUIET 1` | no |
| `DROP` / `BUSYDROP` | `1708197 DROP 6 00000000` / never flown | no |
| `SELFRESET` | `228700 SELFRESET 0` (sw03-q3wrong) | yes: a further boot of the life |
| `REREAD` | `5006 REREAD 1` (peek1) | yes: every check fails |
| `TAKE`, `MARK` | `5005 TAKE 1 2` (marks only) | no |

## Judging

`judge.py` reads `bench.log`, `store.txt`, `plan.txt` and, where present, `renode.log` and `time.txt`.
Void: a missing `MODEL`, `END`, planned `BOOT`/`RESET`/`INJECT`/`ACK` or dump, a file that ends inside
itself. An absent firmware event is a fail. `run-completes` also fails without the script's marker or
with Renode's exit code not 0.

## Measured (sw02; virtual us; the model's constant beside)

| Constant | Model | n | min | median | max | Run |
|---|---:|---:|---:|---:|---:|---|
| `INJECT` to `PUMP 0`, illegal in thread | 147 | 100 | 153 | 153.5 | 155 | q2 |
| same, illegal in interrupt | 147 | 100 | 147 | 147 | 149 | q2 |
| same, panic | 147 | 100 | 116 | 116 | 118 | q2 |
| `INJECT` to the pointer read, thread and panic / interrupt | 0 | 200 / 100 | 4 / 0 | 4 / 0 | 5 / 1 | q2 |
| last `DEPTH` to handler, guard | 147 + 0..1000 | 30 | 151 | 152 | 153 | q1 |
| same, sentinel | same | 30 | 111 | 113 | 114 | q1 |
| levels / `INJECT` to handler | 9..12 / - | 30 | 13 / 11 670 | 13 / 11 914 | 13 / 12 160 | q1 |
| `k_timer` lateness from `sw_job_begin` | 0..500 | 100 | -489 | -254.5 | -1 | q2, load3 |
| healthy job, begin to end (under the draw) | 40 000 | 1155 | 1 523 | 20 047 | 39 478 | extra |
| a byte to `REPORT` / a store read | 2 / 1 | 400 | 0.03 / 0.11 | 0.03 / 0.11 | 0.05 / 0.11 | q2 |
| boot report complete after reset | 310 | 20 | 169 | 169 | 169 | load3 |
| reset to first statement of `sw_app_start`'s reads | 119..176 | - | 118 | | | smoke2 |
| cut to reset | 42 | 10 | 37 | 37 | 37 | sup |
| program time a word | 500 | | 500 | | 500 | every run |
| kind 4 record from a timer interrupt, job line pending | works | 63 of 100 pending | | 100 of 100 valid | | q2, load3 |

## Cost

A level 2 run (8 to 10 lives, smoke, 60 ms timer; 20 seeds, `sw02-load3`): Renode wall 8.3 to 10.5 s
(median 9.5), processor 14.4 to 18.1 s (16.3), peak RSS 741 to 814 MB, log 455 to 604 lines, 8 to
11 kB, virtual time 2.5 to 3.7 s. Seed 1 twice: `cmp` equal for `bench.log` and `store.txt`, in the
same pod and across pods. A wall limit of 60 s by pid fits. Memory grows with resets (300 lives:
3.17 GB, `sw02-q2`) and with a never-sleeping firmware (2.7 GB after 3.3 virtual s).
