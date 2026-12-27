# UndaVerde: scenario design (three levels)

## Story

A boulevard with four intersections is to get a green wave. Each cabinet has one STM32F4
controller (Zephyr 4.4.1) and one signal head; all four run the same program and learn which
intersection they are from two strap pins. Before they can ride a wave, each must run its own
intersection safely. Levels add up: a level judges everything below it, on its own run.

| level | the student adds | virtual s | the centre sends | student files |
|---|---|---:|---|---|
| 1 | the local signal plan (R1..R7) | 60 | nothing | `seq.c`, `plan.c`, `control.c` |
| 2 | frames, corridor time, green wave, silence, fail-safe flash and RESET (R8..R10, R13, R14) | 65 | SYNC, RESET, bad and foreign frames | and `frame.c` |
| 3 | plan change and emergency preemption (R11, R12) | 90 | and PLAN, PREEMPT, RELEASE | the same |

A level's starter is the solution below it. Only level 1 has a grader, starter, statement and
image; levels 2 and 3 have a reference (`reference/firmware-l2`, `-l3`), a host model and a host
suite.

```
 configuration block (width, plan)          trusted signal head (SignalHead.cs)
            |                                  lamps <-- PB0..PB7      -> lamps<i>.log
   4 x controller (participant ELF)            button --> PC8          -> io<i>.log
            |                                  straps --> PC2, PC3
   USART3 -- RS-485 hub (silent at level 1; CentreModel.cs at 2, 3)    -> bus.log, centre.log
```

Times are bench milliseconds: the bench runs ten times faster than the street.

## The rules and where their numbers come from

| # | Rule | Limit | Source of the number |
|---|---|---|---|
| R1 | Start-up: flashing yellow, then all red, then MAIN green | flashing within 500 ms of boot, for 1000..2500 ms; all red 300..800 ms | the statement's start-up sequence; 500 ms reaction allowance; nominal 1.5 and 0.5 bench s (15 and 5 s street) |
| R2 | No conflicting greens or yellows; PED green never with MAIN | no interval | conflict matrix of the eight lamps |
| R3 | MAIN, yellow, all red, CROSS, yellow, all red | yellow 300 +/- 15 ms; all red 100 +/- 10 ms | 3 s and 1 s street at the 10x clock; tolerance of the SPEC |
| R4 | Minimum green | 1000 ms | 10 s street |
| R5 | Cycle and MAIN green follow the plan | +/- 20 ms; +/- 30 ms | drawn plan, cycle 6000..10000 ms; a 300 ppm crystal is 3 ms in 10 s |
| R6 | One pedestrian phase per press, within one cycle | walk 300 +/- 15 ms; clearance ceil(width/12) +/- 10 ms | 3 s street walk; 1.2 m/s walking speed; width 6000..13000 mm drawn |
| R7 | One lamp per group except in the flashing dark halves | no interval | a dark signal is unsafe |

| # | Rule (levels 2 and 3) | Level | Limit |
|---|---|---:|---|
| R8 | A frame with a bad CRC or for another address has no effect | 2 | no reaction |
| R9 | MAIN green on the corridor grid, by rate correction only | 2 | +/- 5 ms; cycle length changes <= 6 ms a cycle |
| R10 | Green wave at 50 km/h street | 2 | band >= 0.75 of the plan's MAIN green |
| R13 | Centre silent: carry on, no flash | 2 | offset +/- 5 ms |
| R14 | Lamp fault: flashing yellows, pedestrian dark, left only by RESET | 2 | within 200 ms; period 50..200 ms, no stretch on or off over 200 ms |
| R11 | New plan at a cycle boundary | 3 | within 2 new cycles |
| R12 | Commanded group green, held until RELEASE, then back in the wave | 3 | within 2500 ms; 2 cycles |

No level asks the student to send STATUS frames: nothing judges them.

## Checks and evidence

Every check is judged per controller and passes when it passes on all four, in every run.  A
check that needs something the firmware does needs it from each controller: a MAIN and a CROSS
green (`conflict-free`), a vehicle green or yellow (`phase-order`), a green that ends
(`min-green`), a complete MAIN green (`cycle-split`), a vehicle green (`no-dark`).

| Check | Weight | Rule | Evidence source | Participant can write it? |
|---|---:|---|---|---|
| `build` | 1 | | compiler output in the sandbox | no (the build is of their files) |
| `host-tests` | 1 | R3..R7 pure functions | values returned to `labkit.hostjudge` | the code yes; the cases and expected values no |
| `trusted-inputs` | 1 | | hashes of the grader's files | no |
| `startup-sequence` | 2 | R1 | `lamps<i>.log` | no (they drive the pins the head logs) |
| `conflict-free` | 3 | R2 | `lamps<i>.log` | no |
| `phase-order` | 2 | R3 | `lamps<i>.log` | no |
| `min-green` | 1 | R4 | `lamps<i>.log` | no |
| `cycle-split` | 2 | R5 | `lamps<i>.log` and the drawn plan | no |
| `pedestrian` | 3 | R6 | `lamps<i>.log` and the drawn presses | no |
| `no-dark` | 1 | R7 | `lamps<i>.log` | no |
| `run-completes` | 1 | | Renode's exit, the END lines, `SYST_RVR` in `io<i>.log`, `tick<i>.log` (every SysTick write) | no log line; the SysTick registers yes, and any write after start-up fails the check |

Level 2 adds `bus-filter` (2), `corridor-offset` (3), `slew-limit` (2), `green-wave` (4),
`holdover-silence` (2) and `fail-safe-flash` (3); level 3 adds `plan-change` (2) and
`preemption` (3). Their evidence is `lamps<i>.log`, `bus.log`, `centre.log` and, for the fault
line, `io<i>.log`; the student writes none of them. A commanded green that ends in the same
microsecond as the PREEMPT line counts as lit at the command.

18 points at level 1. A missing event the trusted side owes (a log, an END line, a press) voids the run; a
missing event the firmware owes (a green, a walk) fails the check (the table in
[TRUSTED.md](TRUSTED.md)). No check reads a console line.

## Interface and given files

The participant writes `src/seq.c`, `src/plan.c`, `src/control.c` and, from level 2,
`src/frame.c`. The given files are
`src/main.c`, `src/rs485.c`, `include/cfg.h`, `include/corridor.h`, `prj.conf`,
`boards/undaverde.overlay`, `CMakeLists.txt` and `tests/`. The grader builds its own copies of
them with the three student files; an edited given file has no effect. The statement is
[ide/problem/problem.md](../ide/problem/problem.md).

## Quick check

`bash firmware/tests/run.sh` compiles the pure functions for the host and runs a few worked
examples. It is not the grade. The graded run is the image's entrypoint
(`docker compose run --rm digital-twin`, the panel's Run button).
