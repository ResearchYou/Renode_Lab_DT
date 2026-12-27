# UndaVerde: scenario design (level 1)

## Story

A boulevard with four intersections is to get a green wave. Each cabinet has one STM32F4
controller (Zephyr 4.4.1) and one signal head; all four run the same program and learn which
intersection they are from two strap pins. Before they can ride a wave, each must run its own
intersection safely. Level 1 is that local signal plan; the corridor bus is silent. Level 2
(clock discipline, the wave, preemption, fail-safe) is not built.

```
 configuration block (width, plan)          trusted signal head (SignalHead.cs)
            |                                  lamps <-- PB0..PB7      -> lamps<i>.log
   4 x controller (participant ELF)            button --> PC8          -> io<i>.log
            |                                  straps --> PC2, PC3
   USART3 -- RS-485 hub (silent)                                       -> bus.log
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

18 points. A missing event the trusted side owes (a log, an END line, a press) voids the run; a
missing event the firmware owes (a green, a walk) fails the check (the table in
[TRUSTED.md](TRUSTED.md)). No check reads a console line.

## Interface and given files

The participant writes `src/seq.c`, `src/plan.c` and `src/control.c`. The given files are
`src/main.c`, `src/rs485.c`, `include/cfg.h`, `include/corridor.h`, `prj.conf`,
`boards/undaverde.overlay`, `CMakeLists.txt` and `tests/`. The grader builds its own copies of
them with the three student files; an edited given file has no effect. The statement is
[ide/problem/problem.md](../ide/problem/problem.md).

## Quick check

`bash firmware/tests/run.sh` compiles the pure functions for the host and runs a few worked
examples. It is not the grade. The graded run is the image's entrypoint
(`docker compose run --rm digital-twin`, the panel's Run button).
