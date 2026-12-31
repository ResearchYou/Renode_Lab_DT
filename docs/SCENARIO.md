# SteadyCut: the scenario

The spindle of a bench CNC router is a three-phase brushless motor with Hall sensors, driven
by one STM32F4 (Zephyr 4.4.1). Level 1 "take the command": six-step commutation from the Hall
code, speed from the edge period, a speed law with a duty clamp, start and stop. Level 2
"keep the drive safe": a phase-current limit of both signs with anti-windup, a stall trip, a
Hall-fault trip, a latched trip and a restart.

## Topology and roles

```
  plan (seed) ---> MotorPlant.cs  <--- duty (TIM1 CH1..3), enables (PD0..2) ---  STM32F4
                   motor, bridge,  --- Hall A,B,C (PB5..7), over-current (PB8) -->  given main.c, sc_io.c,
                   sensors, load   <-> currents, command (registers)                student sc_pure.c, steadycut.c
                   writes motor.log
```

One machine. The plant lives at the model's registers `0x50000000`; `sc_io.c` presents it
through `include/sc.h` and only the layer `sc_*` drives the bridge or reads the sensors.
The student writes `firmware/src/sc_pure.c` (pure functions, host suite) and
`firmware/src/steadycut.c` (`sc_app`); every other file is the harness's own and replaced
before the build. The statements are [level 1](../ide/problem/problem.md) and
[level 2](../levels/2/problem/problem.md). What is trusted: [TRUSTED.md](TRUSTED.md). The
grader is [`grade.py`](../trusted/tools/grade.py), the judge
[`motor.py`](../trusted/model/motor.py)'s `evaluate`, on `motor.log` and the plan alone.

## The motor and its plan

The plant is a six-step brushless motor with two pole pairs, a 24 V supply, 0.7 V body
diodes, per-phase R 0.7 ohm, L 3.0 mH, ke 0.010 V s/rad, inertia 2.0e-5 kg m2, viscous
friction 5.0e-6 and Coulomb friction 0.005 N m; all chosen and drawn within their tolerances
from the seed. Rated phase current 4.0 A; the over-current line rises above it and falls
below it. The bridge is commanded by `B` lines with duties in ten-thousandths; the plant
steps every 20 us and writes `S` every 1 ms, `H` at a Hall edge, `C` for a plan event,
`STAMP`/`LOAD` every 100 ms and `END` at the end.

**Level 1** (about 8 virtual s): a drawn first direction, a start to a high speed (the duty
saturates), a step down, a load step up, a raised command under load, a load step down, two
stop commands (the second ending the last running stretch after the other direction), and a
final stop. **Level 2** (about 11 virtual s): heavy start, load down, a large step down
(braking current), load 32 and a raise from 1700 to 4200 rpm at the current limit, load down,
a jam at speed released after 0.5 s and restart, stop, the other direction and a load step,
one Hall line stuck low or high for 0.5 s and restart, final stop. Every evaluation draws a
new seed; `SC_SEED=<n>` replays one.

## Checks and evidence

Level 1 scores 16 points, level 2 scores 30 points. The order is the one the statements
give for reading; a red `build` or `host-tests` ends the run before the simulation.

| Check | L | W | Threshold | Evidence source | Participant can write it | Why |
|---|---|---:|---|---|---|---|
| `build` | 1,2 | 1 | the two files build | `build.log` | no | west build with the given files |
| `host-tests` | 1,2 | 1 | 16 / 23 drawn cases | `host_tests.log` | no | pure functions judged raw through `labkit.hostjudge` |
| `trusted-inputs` | 1,2 | 1 | no trusted file changed | manifest comparison | no | `labkit.sandbox` compared before the run |
| `run-completes` | 1,2 | 1 | plan ends; budget 80 / 180 processor s; busy at most 90 % | `STAMP`, `END`, plant marker, pace marks | no | `labkit.completion`; what a budget stop means is told below |
| `no-start` | 1,2 | 1 | off before the first nonzero command, on within 50 ms | `B`, `C cmd` | the bridge | R4 |
| `commutation` | 1,2 | 3 | at most 200 us wrong, at least 200 edges right | `H`, `B`, `C cmd` | the bridge | R1 |
| `speed-band` | 1,2 | 3 | 10 % of the command, 10 ms mean, from 0.7 s after a change, at least 120 windows | `S`, `C cmd/load` | no | R2 |
| `stop` | 1,2 | 2 | bridge on in the 100 ms before; off within 20 ms | `B`, `C cmd` | the bridge | R5 |
| `stall-trip` | 2 | 3 | off within 150 ms of the jam, turning at half the command before | `B`, `S`, `C jam` | the bridge | R8 |
| `hall-trip` | 2 | 3 | off within 5 ms of the first invalid code lasting 100 us | `B`, `H`, `C hall` | the bridge | R9 |
| `restart` | 2 | 2 | bridge off 1 ms before, on within 50 ms of the command | `B`, `C cmd` | the bridge | R10 |
| `peak-current` | 2 | 3 | at most 9.0 A, after half the first command | `S` (`ipk`) | no | R6 |
| `over-current-time` | 2 | 3 | at most 20 ms above 4.0 A in any 100 ms, after half the first command | `S` (`over`), `C` | no | R7 |
| `overshoot` | 1,2 | 2 | at most 8 % above a raised command, two raised commands | `S`, `C cmd` | no | R3 |
| `idle` | 1,2 | 1 | at most half of a never-idle processor's instructions | `LOAD` lines | no | R17: a loop that never sleeps |

"No": the harness or the plant writes the file, in a place the participant cannot write, and
no verdict is read from text the firmware prints. The bridge checks see what the firmware
drives through `sc_*`.

Every wrong firmware of the matrix fails at least one run or host check at both seeds (or
has a class in `trusted/mutations/EXPECTED`). Level 1: 13 wrong firmwares + `never_sleeps`
(red-team), 2 host-only, 1 not-required, 3 accepted alternatives. Level 2: 25 wrong
firmwares + `never_sleeps`, 1 host-only, 1 not-required, 6 accepted alternatives.

## Budget, cost and the declared baseline

The processor budget is 80 s at level 1 and 180 s at level 2: three times the dearest accepted
firmware on labkit 1.9.0, up to the next 10 s (`commutation_in_thread` 23.894 s,
`limit_off_until_look` 59.954 s). The busy limit (90 % of the time so far, read at every tenth of
the run) ends most firmwares that never sleep long before that. A run stopped at its budget fails
`run-completes` when no pace mark had been read, fails `idle` when the processor had been busy for
more than half of the time so far, and is void otherwise.

One evaluation costs about 43 s wall at level 1 and 50 s at level 2 on a free node (estimate
from mt02-p3a: Zephyr build 26 s, host suite 3 s, Renode 20 s); measured on the trial images
`mt06-b2`, a level 2 reference evaluation took 37.0 s wall, 20.13 processor s of Renode and
778 MiB peak. A never-sleeping firmware is stopped by the busy limit at 1.6 s of 8.1 s at level 1
(66 processor s) and at 1.1 s of 11 s at level 2 (46 processor s), `mt09-k19b`.

The untouched starter scores `build` and `trusted-inputs` at both levels (2 of 16 and 2 of
30 points): its host suite is red, so no run is flown and `run-completes` is not reached.
That is the declared baseline in `scenario.yaml`.

## Known limits

- Rows on a limit (`motor.ON_A_LIMIT`) get no EXPECTED row: `bang_bang_law` and
  `limit_on_the_line`. The third on-a-limit design, `limit_every_10ms_same_step`, is only a
  patch in `docs/on-a-limit/` (not among the mutants in `trusted/mutations/l2/`). The
  `limit_on_the_line` alternative passes 40 of 40 flown seeds on mt04 but fails speed-band at
  11.9 % on seed 21 of the model study; no limit moved.
- Rows no run can see: `speed_law_in_handler` (`not-required`: meets every behaviour check);
  `invalid_codes_driven` and `integrator_not_held` at level 1 and `limit_of_one_sign` at
  level 2 (`host-only`: the host suite catches them, no run produces the input or the
  difference stays inside the run checks). `stall_underflow` is not host-only: the Hall
  handler's time can be a microsecond after the tick's clock read and it trips at once in a
  run (mt06-m2).
- `antiwindup_duty_only` is written `always=overshoot`: the model fails it in all ten runs
  of seeds 1 and 2 (both seeds, all five tick phases) and in both flights (mt06-m2,
  mt07-m2); over other draws the model catches it on 95 to 99 % (SPEC section 6), so a
  participant with this form passes about one draw in 20 to 100.
- `commands_read_every_100ms` is caught on every seed at both levels after D1's stop pair;
  `bang_bang_law` is accepted on some plans only and sits on a limit.
