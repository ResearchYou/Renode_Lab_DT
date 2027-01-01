# The emulated hardware

One STM32F4 Discovery (Cortex-M4F, Zephyr 4.4.1, 168 MHz) and the trusted model `InterlockingPlant`
on the system bus at `0x50000000`. It is the yard (six sections AW, T1, M, L, T2, AE, two points,
six signals), the trains and the signaller's desk: it watches the outputs of port D, drives the
inputs of port E, writes its own side to `rail.log` and grades nothing the firmware prints on the
console.

The desk register window (`firmware/src/rl_bench.c` holds the same offsets):

| Offset | Access | Meaning |
|---|---|---|
| `0x00` | read | `OP`: 1 set a route, 2 cancel it (level 2); 0 while no request is open |
| `0x04` | read | `ROUTE`: the route number 1..8 |
| `0x08` | write | `ANS_ST`: 0 accepted, 1 refused, 2 failed; answers the request in `ANS_N` |
| `0x0C` | read | `REQ_ID`: the number of the open request |
| `0x10` | write | `LOCKS`: the panel, one bit per section AW (bit 0) to AE (bit 5) |
| `0x14` | write | `ANS_N`: the request the next `ANS_ST` answers |

The pins: PD0 P1 drive, PD1 P1 direction (1 reverse), PD2 P2 drive, PD3 P2 direction, PD4..PD9 green
SW, SE, M1, L1, M2, L2 (low is red). Inputs: PE0..PE5 track circuits AW, T1, M, L, T2, AE (1 free),
PE6..PE9 P1 normal, P1 reverse, P2 normal, P2 reverse (both 0 while a point moves).

## The report

After a run, `/workspace/output/results.json` and `/workspace/output/report.html` show the score and
one row per check (`build`, `host-tests`, `trusted-inputs`, `run-completes`, then the run checks of
the level). `build.log` holds the compiler output, `host_tests.log` the pure-function cases,
`plan.txt` the drawn plan, `rail.log` the yard's event log; `renode.log` and `console.log` are
Renode's and the firmware's console output. The seed printed with the run replays it.

## Reading `rail.log`

Each line is `<t_us> KIND ...` in virtual microseconds; `0 MODEL raillock 1 level= seed=` is the
first line and `END` the last.

| Line | Written when |
|---|---|
| `REQ n= i= op=set\|cancel route=` | a request is offered |
| `ANS n= st=accepted\|refused\|failed` | the firmware's answer |
| `SIG sig= val=0\|1` | a green signal pin changes |
| `DRIVE p= val=0\|1 dir=normal\|reverse` | a point drive changes |
| `DET p= normal= reverse=` | a point detection input changes |
| `TC sec= val=0\|1` | a track circuit input changes (1 free; flicker included) |
| `POINT p= pos=normal\|reverse\|moving\|mid` | the true position of a point |
| `TRAIN id= sec= action=spawn\|enter\|leave\|stop\|out` | a train moves |
| `LOCKS mask=` | the panel changes |
| `PFAULT`, `PDROP`, `FLICKER` | a drawn point fault, loss of detection, or flicker |
| `NEAR kind=drive_occupied` | a point driven under a train |
| `ACCIDENT kind=collision\|derail` | an accident |
| `STAMP` every 100 ms, `END` | the model's own clock; the run is over |

The run is judged from `rail.log` and the plan. An absent `MODEL`, `END` or `STAMP` makes the run
void, an absent or wrong answer or signal fails its check.
