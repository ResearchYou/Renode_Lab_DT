# StackWatch: the design

A field pump controller (one STM32F4, Zephyr 4.4.1) is made to die in drawn ways by a trusted
bench, is reset by it after a drawn watchdog time with the RAM filled, and is graded on the crash
record it left in a store that survives the reset, on the pump being off in time and on what it
reports at the next boot.

```
  bench commands, job dispatch: nvic@61    <-------  PumpBench.cs (trusted)
  fault line: nvic@62, acknowledgement: nvic@63      store (128 words, kept over reset)
  STM32F4 (given main.c, jobs, access code;  <---->  pump register, report register
           student watch.c, watch_pure.c)            writes bench.log and the store dumps
```

Level 1: the record, the ring, the report, the pump. Level 2: the overflow, the supervision of
jobs, the cut and the silent death (R13). Registers, draw and log: [TRUSTED.md](TRUSTED.md),
[watch.h](../firmware/include/watch.h), [watch.py](../trusted/model/watch.py). Differences from the
design: [SPEC-DELTA-sw06.md](SPEC-DELTA-sw06.md).

## Grading

[`grade.py`](../trusted/tools/grade.py) takes `src/watch_pure.c` and `src/watch.c` only (links and
files over 1 MiB are refused), builds them into its own copy of the given files as the sandbox
user (level 1 with `-DSW_JOB_HOOKS=0`: the workers call no hook), refuses a build in which a name
of the harness is defined twice, runs the host suite, compares the trusted files, draws the seed,
flies one run and judges `bench.log`, the store dumps and the plan with `watch.evaluate`. A red
host suite ends the evaluation before Renode.

## Evidence (gate item b)

| Check | L | W | Threshold and why | Evidence source | Can the participant write it? |
|---|---|---:|---|---|---|
| `build` | 1/2 | 1 | builds, no harness name defined twice | the compiler, `nm` | no |
| `host-tests` | 1/2 | 1 | every case of the pure functions | raw values through `labkit.hostjudge` | in-process forgeable, weight 1 |
| `trusted-inputs` | 1/2 | 1 | no trusted file differs | `labkit.sandbox.Manifest` | no |
| `record-written` | 1/2 | 3 | one new valid record a crash, complete before the reset (W, 120 ms or more) | store dumps | the store words, which is the subject |
| `record-content` | 1/2 | 3 | kind, context, job, code, pc, lr as injected | dumps, `INJECT` | the record only |
| `ring-sequence` | 1/2 | 3 | the number grows by one; the last 3 records survive | dumps | the store words |
| `boot-report` | 1/2 | 3 | the newest record, 20 ms from the reset (a 10 ms settle passes) | `FRAME`, `BOOT`, dumps | the bytes |
| `safe-state` | 1/2 | 3 | 1000 us: the hook runs at about 150 us, the record takes 5 ms | `INJECT`, `PUMP` | the pump writes |
| `restart-hold` | 1/2 | 3 | held until the acknowledgement, else on within 20 ms (a 10 ms poll passes) | `BOOT`, `ACK`, `PUMP` | the pump writes |
| `quiet-life` | 1/2 | 2 | a healthy life changes no record, pump stays on | dumps, `QUIET`, `PUMP` | as above |
| `overflow` | 2 | 3 | 3000 us after the last `DEPTH` | `INJECT`, `DEPTH`, `PUMP`, dumps | `DEPTH` is reachable: more than 16 lines or one after 20 ms fails |
| `supervision` | 2 | 3 | 100 ms and 2 ms of grain; no healthy job (36 ms at most drawn) taken for hung | `INJECT`, `BODY`, `PUMP`, dumps | the record, the pump and `BODY` (the first one, at most 5 ms after `INJECT`) |
| `cut` | 2 | 3 | the previous record reported, the torn slot used again | `CUT`, `FRAME`, dumps | no influence on the cut |
| `silent-death` | 2 | 3 | one record of kind 5 a death that left none, before the report | dumps, `INJECT`, `FRAME` | the store words and report bytes |
| `run-completes` | 1/2 | 1 | the plan's virtual length within the processor budget | the bench's `STAMP` and `END`, Renode's exit code, script marker | no |

Level 1 sums to 24 points, level 2 to 36.

## Completion and the processor budget

`labkit.completion.judge` reads the bench's own `<t_us> STAMP` lines (every 100 ms of virtual
time) with the plan's length as `planned_s`. A run stopped at its processor budget fails when it
had come less than half of the plan and is void otherwise. A wall limit, an emulator crash, a build
at its limit, a log without the bench's `MODEL` line (Renode exits 0 after a C# compile error) or a
missing trusted event void the evaluation.

## What the twin cannot see

No MPU guard (a board's would trap an overflow earlier), no faults for a null write, a divide by
zero, an unaligned access or a jump to unmapped memory, no escalation of a second fault. Stack
depth, power and a real watchdog are not modelled.

## Costs behind the limits

[MEASUREMENTS.md](MEASUREMENTS.md).
