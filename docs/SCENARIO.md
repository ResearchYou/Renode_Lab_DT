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

A level's starter is the solution below it in the student's files, with the level's given files
and, for what is new, a stub that builds and does nothing (`frame.c` at level 2, `plan_decode` at
level 3). Each level has its own starter, statement, hints and image ([levels](../levels/README.md)).
An evaluation flies two seeds at level 1 and one at levels 2 and 3, and ends at the first run that
does not complete. What fails and what voids is in [TRUSTED.md](TRUSTED.md).

| level | starter | statement | hints | points | typed lines to the reference |
|---|---|---|---|---:|---:|
| 1 | `firmware/` | [problem](../ide/problem/problem.md) | [hints](hints-l1.md) | 18 | 157 |
| 2 | `levels/2/firmware/` | [problem](../levels/2/problem/problem.md) | [hints](hints-l2.md) | 34 | 172 |
| 3 | `levels/3/firmware/` | [problem](../levels/3/problem/problem.md) | [hints](hints-l3.md) | 39 | 86 |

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

| Check | Level | Weight | Rule | Evidence source | Participant can write it? |
|---|---:|---:|---|---|---|
| `build` | 1 | 1 | | compiler output in the sandbox | no (the build is of their files) |
| `host-tests` | 1 | 1 | pure functions (R3..R7; 2: CRC and parser; 3: `plan_decode`) | values returned to `labkit.hostjudge` | the code yes; the cases and expected values no |
| `trusted-inputs` | 1 | 1 | | hashes of the grader's files | no |
| `startup-sequence` | 1 | 2 | R1 | `lamps<i>.log` | no (they drive the pins the head logs) |
| `conflict-free` | 1 | 3 | R2 | `lamps<i>.log` | no |
| `phase-order` | 1 | 2 | R3 | `lamps<i>.log` | no |
| `min-green` | 1 | 1 | R4 | `lamps<i>.log` | no |
| `cycle-split` | 1 | 2 | R5 | `lamps<i>.log` and the drawn plan | no |
| `pedestrian` | 1 | 3 | R6 | `lamps<i>.log` and the drawn presses | no |
| `no-dark` | 1 | 1 | R7 | `lamps<i>.log` | no |
| `bus-filter` | 2 | 2 | R8 | `bus.log` (the centre's bad frames) and `lamps<i>.log` | no |
| `corridor-offset` | 2 | 3 | R9 | `lamps<i>.log`, `centre.log` | no |
| `slew-limit` | 2 | 2 | R9 | `lamps<i>.log` | no |
| `green-wave` | 2 | 4 | R10 | `lamps<i>.log` of the four | no |
| `holdover-silence` | 2 | 2 | R13 | `centre.log` and `lamps<i>.log` | no |
| `fail-safe-flash` | 2 | 3 | R14 | `io<i>.log` (the fault line), `centre.log` (RESET), `lamps<i>.log` | no |
| `plan-change` | 3 | 2 | R11 | `centre.log` (PLAN) and `lamps<i>.log` | no |
| `preemption` | 3 | 3 | R12 | `centre.log` (PREEMPT, RELEASE) and `lamps<i>.log` | no |
| `run-completes` | 1 | 1 | | Renode's exit, the END lines, `SYST_RVR` in `io<i>.log`, `tick<i>.log` (every SysTick write) | no log line; the SysTick registers yes, and any write after start-up fails the check |

A level lists the checks of the levels below it, judged on its own run. A commanded green that ends
in the same microsecond as the PREEMPT line counts as lit at the command.

18, 34 and 39 points. A missing event the trusted side owes (a log, an END line, a press) voids the run; a
missing event the firmware owes (a green, a walk) fails the check (the table in
[TRUSTED.md](TRUSTED.md)). No check reads a console line.

## Interface and given files

The participant writes `src/seq.c`, `src/plan.c`, `src/control.c` and, from level 2,
`src/frame.c`. The given files are
`src/main.c`, `src/rs485.c`, `include/cfg.h`, `include/corridor.h`, `prj.conf`,
`boards/undaverde.overlay`, `CMakeLists.txt` and `tests/`. The grader builds its own copies of
them with the student files of the level; an edited given file has no effect. Levels 2 and 3
differ from level 1 in two given files (`corridor.h`: the frame types; `CMakeLists.txt`:
`src/frame.c`) and add no hardware: the fault line (PC9) and the bus are already wired and unused
at level 1.

## Quick check

`bash firmware/tests/run.sh` compiles the pure functions for the host and runs a few worked
examples (8 at level 1, 9 from level 2). It is not the grade. At level 2 one case fails until the
CRC exists; at level 3 the quick check does not test `plan_decode` and passes on the starter. The graded run is the image's entrypoint
(`docker compose run --rm digital-twin`, the panel's Run button).
