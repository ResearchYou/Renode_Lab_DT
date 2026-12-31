# QuietTick: the design

A gas-meter logger on a lamp post counts pulses, reads a temperature on an absolute grid and answers
a concentrator when asked. It lives on one battery, so it is judged by its answers and by what the
processor does between them.

```
  concentrator link: USART2  <---------------------->  MeterPeer.cs (trusted)
  STM32F4 (given main.c, meter_io.c; student app.c) <-- registers, nvic@62 -->  writes peer.log
  console: UART4 (not graded)
```

One machine, 30 virtual s a run, one drawn seed an evaluation. Level 1 is the event-driven logger on
a ticking kernel; level 2 adds tickless operation, the cost of a pulse and a period changed in
flight, and the deferred answer window: a command-3 request carries `t` ms and its
first answer byte lies in `[tr + t, tr + t + 1600 us]`. Registers, frames and the draw: [TRUSTED.md](TRUSTED.md),
[meter.h](../firmware/include/meter.h), [meter.py](../trusted/model/meter.py). Every draw holds 3 or 4 instants at which two or three pulses
are raised together, one of them in a quiet stretch (`meter.together`).

## Grading

[`grade.py`](../trusted/tools/grade.py) takes the student's files only (`src/meter_pure.c`,
`src/app.c`, at level 2 `app.conf`; links and files over 1 MiB are refused, `app.conf` is reduced to
`CONFIG_TICKLESS_KERNEL=y|n`), builds them into its own copy of the given files as the sandbox user,
runs the host suite, compares the trusted files, draws the seed, flies the run and judges `peer.log`
with `meter.evaluate`. A red host suite ends the evaluation before Renode.

## Evidence (gate item b)

| Check | L | W | Threshold and why | Evidence source | Can the participant write it? |
|---|---|---:|---|---|---|
| `build` | 1/2 | 1 | builds; `app.conf` holds only its one option | the compiler, the grader's `app.conf` filter | no |
| `host-tests` | 1/2 | 1 | every case of the pure functions | raw values through `labkit.hostjudge` | in-process forgeable, weight 1 |
| `trusted-inputs` | 1/2 | 1 | no trusted file differs | `labkit.sandbox.Manifest` | no |
| `answers` | 1/2 | 3 | one right answer a request, after its last byte: the frame protocol | `REQ` (trusted), `ANS` | the bytes only |
| `answer-deadline` | 1/2 | 2 | 2000 us: above any woken design (about 25 us), below a 2 ms poll | `REQ`, `ANS` times (model time) | no |
| `pulse-count` | 1/2 | 3 | between the pulses 20 us before the request and those before the answer | `EDGE`, `REQ` (trusted), `ANS` | the number only |
| `temp-value` | 1/2 | 2 | the last value read | `TEMPRD`, `ANS` | the number only |
| `temp-grid` | 1/2 | 3 | -600/+2000 us: clock drift 300 us in 30 s; a relative sleep loses a tick a period | `START`, `TEMPRD` | only by reading in time |
| `idle-cost` | 1/2 | 4 | L1 600 000, L2 18 000 instr/s in the quiet windows, while 90 % answered and half the reads made; never over 2 000 000 in 100 ms | `WIN`, `SAMPLE`, `CUT` (CPU counter) | no |
| `pulse-cost` | 2 | 2 | 5000 instr a pulse over the idle rate, 90 % taken in the burst | `BWIN`, `WIN`, `PRD` | no |
| `period-change` | 2 | 3 | the next old instant, then the new period from it | `START`, `REQ`, `TEMPRD`, `ANS` | only by reading in time |
| `deferred-deadline` | 2 | 3 | first answer byte from `tr + t` to `tr + t + 1600 us`; two requests may overlap; `answer-deadline` excludes command 3 | `REQ` last byte and `ANS` first byte (model time) | the bytes and timing only |
| `run-completes` | 1/2 | 1 | the 30 s were flown within the processor budget | `SAMPLE` stamps, `END`, Renode's exit code, script marker | no |

Level 1 sums to 21 points, level 2 to 29.

## Completion and the processor budget

`labkit.completion.judge` reads the peer's own `<t_us> SAMPLE instr=` stamps (every 100 ms of virtual
time). A run stopped at its processor budget fails when it had come less than half of its 30 s and
is void otherwise. A wall limit, an emulator crash, a build at its limit, a log without the peer's
`MODEL` line (Renode exits 0 after a C# compile error) or a missing trusted event void the
evaluation. Above 2 000 000 instructions in 100 ms the peer halts the processor, so a firmware that
never sleeps ends its run at once and fails on its own checks. A jump to an address without memory ends the
run too and fails `run-completes`; the platform's banks that the board does not have are unregistered.

## What the twin cannot see

Renode does not count a branch to itself (`for (;;);`) and reports it as waiting, so a level 1
firmware with `main` parked in an empty loop passes. Current, battery life, Sleep against Stop,
wake-up time, flash wait states and stack depth are not modelled.

## Costs behind the limits

[MEASUREMENTS.md](MEASUREMENTS.md).
