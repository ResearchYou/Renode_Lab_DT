# TimeCage: scenario design (three levels)

## Story

A laboratory oven controller (STM32F4 Discovery, Zephyr 4.4.1, 2000 ticks a second) runs four periodic jobs:
sensor read, heater control, alarm scan, status report. The control law sometimes runs away. The alarm scan must
still meet its deadline. The work of a job is the given `cage_step(job)`; the student writes when each job runs.

| level | the student adds | points | starter | statement | hints | typed lines to the reference |
|---|---|---:|---|---|---|---:|
| 1 | deadline-monotonic priorities, response-time analysis, release on an absolute grid | 18 | `firmware/` | [problem](../ide/problem/problem.md) | [hints](hints-l1.md) | 62 |
| 2 | budgets, overrun and miss reports, the emergency table and back | 34 | `levels/2/firmware/` | [problem](../levels/2/problem/problem.md) | [hints](hints-l2.md) | 80 |
| 3 | a release that never returns, cut by processor time and created again | 38 | `levels/3/firmware/` | [problem](../levels/3/problem/problem.md) | [hints](hints-l3.md) | 73 |

The harness owns `src/main.c`, `src/cage.c`, `include/cage.h`, `include/sched.h`, `prj.conf`, `CMakeLists.txt`; the
student owns `src/sched.c` and `src/sched_pure.c`. A level's starter is the reference of the level below in those two
files, plus the stubs of what is new (level 1: every function, none with an answer).

```
  STM32F4: sched.c, sched_pure.c + given main.c, cage.c  <- registers 0x50000000, nvic@62 ->  OvenBench.cs -> oven.log
```

Registers, log lines and the requirements R1 to R19 with their numbers: the SPEC (`factory/plans/timecage`) and
[TRUSTED](TRUSTED.md); level 3's one-tick allowance: [SPEC-DELTA-tc08](SPEC-DELTA-tc08.md).

## An evaluation

Build the two files with the given ones (as the sandbox user), run the host suite of the level, compare the trusted
files, draw two seeds, fly 20 virtual s for each, judge each run from `oven.log` and its plan. A check passes when it
passes in both runs. A red build or host suite ends the evaluation before the runs. Code:
[`grade.py`](../trusted/tools/grade.py), [`table.py`](../trusted/tools/table.py).

Time: the processor budget of a run is a constant per level (50, 50, 80 s: 3 times the reference's worst) and the only time limit that fails
firmware (`run-completes`). The wall limit of a run is what is left of 290 s; it, a run not started because less than
30 s are left (the node was slow: evaluate again), an emulator crash, a build stopped at 120 s and a missing trusted
`END` void the evaluation (exit 3).

## Checks and evidence

| check | level | W | evidence source | can the participant write it? |
|---|---|---:|---|---|
| `build` | 1-3 | 1 | compiler | no |
| `host-tests` | 1-3 | 1 | raw values of the pure functions (`labkit.hostjudge`) | weight 1, forgeable in-process |
| `trusted-inputs` | 1-3 | 1 | comparison of the harness's files before and after the build | no |
| `analysis` | 1-3 | 3 | `TABLE`, `AN`, `START`, first `S` | the values only, judged against the model's table |
| `release-once` | 1-3 | 3 | `B`, `S`, `X`, `BAD` | only by doing the work |
| `release-latency` | 1-3 | 2 | `START`, `S` | no (model time) |
| `deadline` | 1-3 | 3 | `S` | no |
| `priority` | 1-3 | 3 | `S` | no |
| `critical-deadline` | 2-3 | 4 | `S`, `CMD` | no |
| `budget-cut` | 2-3 | 3 | `S` | no |
| `overrun-report` | 2-3 | 2 | `OVR`, `S` | judged against the steps |
| `mode-change` | 2-3 | 3 | `CMD`, `S` | no |
| `mode-return` | 2-3 | 2 | `CMD`, `S` | no |
| `miss-report` | 2-3 | 2 | `MISS`, `BLOCK`, `S` | judged against the steps |
| `stuck-cut` | 3 | 4 | `S`, `SPIN`, `OVR` | judged against the steps and spin rounds |
| `run-completes` | 1-3 | 1 | `END`, `FLOOD`, Renode exit code 0, the script's end marker, the processor seconds | the flood only |

A reason text names the job, the release, the measured value, the limit and the time in the log. When the firmware's
console holds a line that starts with `TIMECAGE:`, the first failing check quotes it.

## The lab's kernel

Every build and the images carry [`usage_isr_trap.patch`](../trusted/kernel/usage_isr_trap.patch): reading a thread's
run-time statistics in an interrupt stops the firmware with a console line.
With [`thread_create_isr_trap.patch`](../trusted/kernel/thread_create_isr_trap.patch) creating a thread in an
interrupt handler does the same.
