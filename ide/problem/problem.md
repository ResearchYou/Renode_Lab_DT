# SlideStage, level 1: a stepper sample stage that loses no step

**This statement is the standard.** The stage, the rules and the numbers are the lab's own.

## Story

A slide scanner moves a glass slide under a microscope on two axes, x and y, each driven by a stepper motor. The pictures are stitched together by position, so one lost step ruins them. The stage has no encoder: nothing tells your firmware that a step was lost, so every motion has to stay inside what the rotor can follow. A request gives a target in micrometres. Your firmware converts it to steps, speeds up and slows down within the limits, drives the pins STEP and DIR, and answers with the position the stage really holds. Level 1 uses only x, starts at zero and needs no homing.

## What you get

| File in `firmware/` | What is in it |
|---|---|
| yours: `src/ss_pure.c`, `src/ss_pure.h` | five pure functions |
| yours: `src/slidestage.c` | `ss_start`, `ss_move`, `ss_home`: timer, pins, motion |
| given: `include/`, `src/main.c`, `src/ss_bench.c`, build files, `tests/` | headers, bench, loop, sample suite |

The grader builds your three files together with its own copy of the given ones; a change to any other file has no effect. It also compiles `src/ss_pure.c` on the grader's computer, without Zephyr, so include only `ss_pure.h`, `ss.h` and standard headers there.

`main.c` calls `ss_bench_init` and `ss_start` once and then repeats: `ss_bench_wait` takes the next job, `ss_move` or `ss_home` carries it out. Your three functions run on the main thread (stack 4096 bytes) and may sleep. Give each job's result with `ss_bench_answer`: it only writes registers and returns at once, so you may call it from main or from the timer interrupt.

| Prototype | Who; thread; may wait? |
|---|---|
| `void ss_start(void)` | yours; by `main.c`; main; yes |
| `void ss_move(int32_t x_um, int32_t y_um)` | yours; by `main.c`; main; yes |
| `void ss_home(void)` | yours; by `main.c`; main; yes; unused at level 1 |
| `void ss_bench_init(void)` | given; pins, clock, interrupt; main; no |
| `void ss_bench_wait(struct ss_request *req)` | given; next job in `req` (`n`, `op` 1 move/2 homing, `x`, `y`); main; yes |
| `void ss_bench_answer(enum ss_status st, int32_t x_um, int32_t y_um)` | given; sends status, x, y in um; main or timer interrupt; no |
| `int ss_bench_take_stop(void)` | given; 1 once per early-end ask, else 0; interrupt-safe; no; level 2 |
| `uint32_t ss_now_us(void)` | given; microsecond clock; no |
| `void ss_pin_step(int axis, int val)` | given; output low/high (0 = x PD0, 1 = y PD3); no |
| `void ss_pin_dir(int axis, int val)` | given; output (PD1 x, PD4 y; 1 = positive); no |
| `void ss_pin_enable(int axis, int val)` | given; output (PD2 x, PD5 y; 1 = high); no |
| `int ss_pin_home(int axis)` | given; input PC6 (x) or PC7 (y), 1 = closed; no; level 2 |
| `int ss_pin_mark(void)` | given; input PC8, 1 = closed; no; level 2 |

| Value | Meaning at this level |
|---|---|
| `SS_DONE` | carried out; after a move, x and y are the rounded asked position |
| `SS_REFUSED` | asked position outside range; no motion, no pulse |
| `SS_FAULT` | for the belt check of level 2; never right at level 1 |

## Terms

- **stepper motor**: a motor that turns by one step for every pulse.
- **pulse**: a pin going high and low again.
- **step**: the smallest movement of an axis, 83/8 um (10.375 um).
- **step pulse**: one rising edge on STEP; it asks for one step.
- **STEP**: the step pin (PD0 x, PD3 y).
- **DIR**: direction pin (PD1 x, PD4 y; high positive).
- **ENABLE**: enable pin (PD2 x, PD5 y).
- **rotor**: the turning part of the motor; the bench simulates how fast it can follow.
- **lost step**: a step pulse the rotor could not follow. The stage stays where it was and the log says `LOST`.
- **start-stop speed**: the speed at which a motion may start or end at once, 100 steps/s.
- **top speed**: the highest speed you may use, 1900 steps/s.
- **acceleration**: how fast the speed changes; at most 20,000 steps/s^2.
- **ramp**: the part of a motion where the speed rises or falls.
- **cruise**: the part at constant speed between the two ramps.
- **peak speed**: the highest speed a motion reaches; a short one stays below the top speed.
- **interval**: the time in microseconds from one step pulse to the next.
- **trapezoid**: the shape ramp up, cruise, ramp down.
- **soft limit**: the farthest target allowed, 25,000 um either way.
- **target**: the position a move is asked to reach, in micrometres.
- **request**: one bench job (move, or level 2 homing), numbered `n`.
- **answer**: status and position sent once with `ss_bench_answer`.
- **reversal**: a move in the direction opposite to the last step of that axis.
- **ideal move**: the fastest move from rest to rest within your limits; the deadlines come from it.
- **tick**: one count of your timer, 1 to 10 us.
- **fault**: the status for a slipped belt; never right at level 1.
- **axis**: x or y.
- **bench**: the trusted part of the lab: it sends the requests, simulates the stage and writes the log.
- **harness**: all given files; the grader uses its own copy.
- **pure function**: a function that uses only its arguments, so it can be tested on the **host**, the grader's computer.
- **firmware**: the program built from your three files and the given ones.
- **STAMP**: a line the bench writes every 100 ms; **END**: its last line.
- **Renode**: the emulator the firmware runs in; **virtual time**: the time inside it, used in the log.
- **true position**: where the stage really is, counted from zero.
- **REQ**, **ANS**: log lines of request, answer.
- **deadline**: 1.5 times the ideal move plus 20 ms on a reversal; **pause**: the 20 ms of rest before a reversal.
- **refused**: the status for a target outside the soft limits.
- **marker**: the line that shows that the simulation came to its end.
- **status**: `done`, `refused` or `fault`; **motion**: any stretch of step pulses, a move or a homing.

## The stage and its rotor

| Quantity | Value |
|---|---|
| step fraction | 83/8 um = 10.375 um; does not divide a micrometre evenly |
| pins | x: STEP PD0, DIR PD1, ENABLE PD2; y: STEP PD3, DIR PD4, ENABLE PD5; inputs PC6, PC7, PC8 (level 2) |

| Limit | start-stop speed | top speed | acceleration |
|---|---|---|---|
| You keep | 100 steps/s | 1900 steps/s | 20,000 steps/s^2 |
| The rotor bears | 115 steps/s | 2090 steps/s | 23,000 steps/s^2 |

Plan with the first row. The second is what the rotor follows; it leaves room for intervals rounded to a tick. The bench measures acceleration over 20 ms.

A rising edge on STEP asks for a step; the falling edge and the time in between do not matter. DIR is read at the rising edge and needs no lead time. If the rotor cannot follow, the step is lost: the true position stays behind, the log says `LOST` with the reason, and the run goes on.

ENABLE has to be high at every step pulse; a pulse while it is low moves nothing and fails `enable`. You may switch it off between moves, but not while the axis runs faster than 115 steps/s: that takes the last step back (`LOST ... back=1`). Slow down to the start-stop speed first. **The first interval counts from the rising edge of ENABLE**, or from the last pulse if ENABLE stayed high: a first pulse sent together with ENABLE is a lost step. Wait `ss_interval_us(0, ...)` before it.

## The timer

TIM2 is clocked at 84 MHz: a prescaler value of 83 gives a count of 1 us. Any resolution from 1 us to 10 us will do. You may write TIM2's registers directly; no Zephyr counter driver is needed. Toggle STEP in code, with `ss_pin_step`, from the timer interrupt, or from a thread that the interrupt wakes: the PWM output of a timer does not reach the stage. Round an interval to the nearest tick, up or down; the rotor's tolerance covers it.

## The pure functions

The host suite draws new arguments at every run, inside the ranges the table names. What stands under "Not judged" is never asked.

| Prototype | What it returns | Not judged |
|---|---|---|
| `int32_t ss_um_to_steps(int32_t um)` | any int32 in +/-1,000,000 um: nearest step, ties away from zero, `sign(um)*floor((abs(um)*8*2+83)/(2*83))` = round(um*8/83); 83 odd, so no exact um tie | full int32 range overflow |
| `int32_t ss_steps_to_um(int32_t steps)` | any int32 in +/-100,000 steps: nearest um, ties away from zero, `sign(s)*floor((abs(s)*83*2+8)/(2*8))`; exact ties when `steps` is 4 mod 8 | overflow |
| `uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a)` | `v1 > v0`: integer floor of `(v1^2-v0^2)/(2*a)`; `v1 <= v0` (including `v1 = v0`): 0 | a=0 |
| `void ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a, struct ss_shape *out)` | totals 0 to 5000 for the limits (100,1900,20000) or the calibration example (200,2000,10000): `n_up`, `n_cruise`, `n_down` exact, `v_peak` within 1 (integer square root). `r = ss_ramp_steps(v0,vmax,a)`; if `r > 0` and `total >= 2*r`: `n_up = n_down = r`, `n_cruise = total-2*r`, `v_peak = vmax`; else `n_up = n_down = floor(total/2)`, `n_cruise = total mod 2`, `v_peak = floor(sqrt(v0^2+2a*n_up))`. total 0: counts 0, `v_peak = v0` (counts only judged). total 1: `0/1/0`, `v0` | other v0/vmax/a |
| `uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a)` | `n` in 0 to `total-1`: up (`k = n`) or down (`k = total-1-n`): nearest of `(sqrt(v0^2+2a(k+1))-sqrt(v0^2+2ak))/a*10^6` us, at least 1; cruise: nearest of `10^6/v_peak` us; suite allows 10 us either way and either peak in cruise | n outside the move |

<!-- example E1 -->
```text
ss_um_to_steps(10)=1
ss_um_to_steps(21)=2
ss_um_to_steps(-10)=-1
ss_um_to_steps(25000)=2410
ss_steps_to_um(1)=10
ss_steps_to_um(8)=83
ss_steps_to_um(-3)=-31
ss_steps_to_um(4)=42
ss_steps_to_um(-4)=-42
ss_steps_to_um(100000)=1037500
```

Ties: 4 and -4 in `ss_steps_to_um`; none in `ss_um_to_steps` (83 odd).

<!-- example E2 -->
```text
ss_ramp_steps(100,1900,20000)=90
ss_ramp_steps(200,2000,10000)=198
ss_ramp_steps(1900,100,20000)=0
ss_ramp_steps(100,100,20000)=0
```

<!-- example E3 -->
```text
ss_move_shape(1000,200,2000,10000)=198/604/198/2000
ss_move_shape(200,200,2000,10000)=100/0/100/1428
ss_move_shape(0,100,1900,20000)=0/0/0/100
ss_move_shape(1,100,1900,20000)=0/1/0/100
ss_move_shape(2,100,1900,20000)=1/0/1/223
```

<!-- example E4 -->
`ss_move_shape(1000,100,1900,20000)`: 90 up, 820 flat, 90 down, peak 1900:

```text
0=6180
1=3820
2=3028
90=526
999=6180
```

The intervals of the way down mirror those of the way up: the last interval of a move equals the first (E4 shows it).

<!-- example E5 -->
The deadline of a move of 1000 steps, as the grader computes it (you do not write this function). The ideal move takes 611579 us; 1.5 times that is 917369 us; a reversal adds the pause: 937369 us.

```text
ss_move_deadline_us(1000,false)=917369
ss_move_deadline_us(1000,true)=937369
```

<!-- example E6 -->
From a level 1 run: request 20, a short move with a reversal. The first three step pulses and the last one are shown.

```text
2216760 REQ n=20 i=19 op=move x=-10625 y=0
2236043 DIR axis=x val=1
2236043 EN axis=x val=1
2242225 STEP axis=x dir=1 en=1
2246044 STEP axis=x dir=1 en=1
2249071 STEP axis=x dir=1 en=1
2309080 STEP axis=x dir=1 en=1
2309082 EN axis=x val=0
2309082 ANS n=20 st=done x=-10624 y=0
```

## The requests

A run has 22 requests: 15 small moves of 9 to 14 um, 2 long moves, 1 medium one (about 200 steps), 2 short ones that never reach the top speed, and 2 targets 300 to 1500 um outside the soft limits. A target is absolute: convert the target itself, not the distance from the last one, or the rounding adds up over the fifteen small moves.

The first request comes after the boot, each further one 1 ms after your answer, and a deadline runs from the moment of its request. A request without an answer is dropped after 12 s; 3 in a row end the run (`GIVEUP`), which fails every run check except `run-completes`.

Answer every request exactly once, after its last step pulse. Every answer, also a refused one, carries the position the stage holds, converted with `ss_steps_to_um`. A target of 25,000 um is allowed, 25,001 um is refused, and refused means no step pulse at all. If the rounded target is the position held already, answer `done` at once without a pulse (deadline 1,000 us).

The bench writes `STAMP` every 100 ms, and `LOAD` right after the first `REQ` and right before `END`. `END` follows the last answer. A normal run takes 2.4 s of virtual time; the script stops it at 41 virtual s.

A run may use 410 s of processor time of the emulator (the reference needs about 26 s). A run that uses them up fails `run-completes` when your firmware used them up: the processor was busy for more than half of the time (then `idle` fails too), or the run got stuck late in a loop that never sleeps. Otherwise the run is not judged: the grading machine was probably busy, so run it again. A run that reaches the wall clock limit of 930 s is not judged either. If your code jumps to an address that is neither RAM nor flash, the run ends at once and fails, and the report names the address.

## The rules

Every rule is measured from `stage.log`; the last column names the check that judges it.

| Rule | What must hold | Limit; from what to what | Check |
|---|---|---|---|
| R1 | every request answered once: `done` legal, `refused` outside the soft limits | exact; each `REQ` to its `ANS` | `answers` |
| R2 | at done the true position is the rounded target step; no step after the answer | exact (0 steps); `ANS` until next `REQ` | `position` |
| R3 | every answer carries true position by `ss_steps_to_um`; refused too | exact step; every `ANS` | `reported` |
| R4 | no lost step; every pulse with ENABLE is followed | exact, rotor rule; every `STEP` | `no-loss` |
| R5 | ENABLE high at every STEP pulse | exact; every `STEP` | `enable` |
| R6 | outside soft limits refused, no motion; 25,000 um allowed, 25,001 um refused, no move beyond 2410 steps either way | exact; `REQ` to `ANS`, every `STEP` | `soft-limit` |
| R7 | after a reversal at least a 20 ms pause before the first step the new way; last pulse one way to first pulse the other on that axis; none otherwise; check allows 500 us less | 20 ms; last `STEP` to first `STEP` across a reversal | `pause` |
| R8 | every move answered within 1.5 times ideal move time, plus 20 ms if it reverses an axis; check allows 500 us more | derived; `REQ` to `ANS` time | `deadline` |
| R9 | pure functions pass the host suite on judged corners | exact; before the run, on the host | `host-tests` |
| R15 | timer interrupt toggling STEP; no timer PWM | exact; no check reads the timer; `no-loss`, `enable` judge pulses; a thread woken by the interrupt is accepted | `no-loss`, `enable` |
| R16 | your firmware waits without keeping the processor busy: it is idle for at least half of the run, from the first `REQ` to `END` | the instructions executed are at most half of those a processor that is never idle executes in the time simulated; limit 50 % | the two `LOAD` lines; first `REQ` to `END` | `idle` |

Ideal move of `D` steps (`v0=100`, `vmax=1900`, `a=20,000` steps/s^2): for `D>=180`, `2*(1900-100)/a+(D-180)/1900` seconds; for `D<180`, `up=floor(D/2)`, `cruise=D mod 2`, `2*(sqrt(100^2+2a*up)-100)/a+cruise/sqrt(100^2+2a*up)` seconds; round up to us. D=1000: ideal 611579 us, deadline 917369 us, reversal 937369 us; D=0: 1,000 us.

**Free:** ramp shape within limits (trapezoid, S-curve, table, per step); interval rounding within 1..10 us; interrupt, or a thread woken by the interrupt; every RAM structure.

## The checks

| Check | Points | Asks |
|---|---:|---|
| `build` | 1 | firmware builds |
| `host-tests` | 1 | R9 host suite |
| `trusted-inputs` | 1 | harness unchanged |
| `run-completes` | 1 | R14 `STAMP`, `END`, exit, marker |
| `answers` | 3 | R1 answered once, right status |
| `position` | 3 | R2 true position = rounded target |
| `reported` | 2 | R3 `ANS` converts to truth |
| `no-loss` | 3 | R4 no lost step |
| `enable` | 2 | R5 ENABLE high at each STEP |
| `soft-limit` | 2 | R6 refused, no motion |
| `pause` | 2 | R7 20 ms pause after reversal |
| `deadline` | 2 | R8 move within deadline |
| `idle` | 2 | R16 idle at least half the run |

25 points in all. A red `build`, `host-tests` or `trusted-inputs` ends the run; the rest is "not run". Read from top; one fault can fail several checks. A check with nothing to judge fails and says so.

## How to run

- Host tests: `bash firmware/tests/run.sh` (`CC=clang` if no `cc`); it compiles only `src/ss_pure.c`; the grader asks other values.
- Grader: **Run** in the IDE panel; each run draws a new seed. Results: `challenge/output` (IDE) or `/workspace/output` (twin), with `report.html`, `stage.log`, other logs.

Only the bench writes `stage.log`; console is not judged. A line: `<virtual us> KIND fields`. Level 1 run:

```text
0 MODEL slidestage 1 level=1 seed=1
100000 STAMP
200000 REQ n=1 i=0 op=move x=13 y=0
200006 DIR axis=x val=1
200006 EN axis=x val=1
210009 STEP axis=x dir=1 en=1
210011 ANS n=1 st=done x=10 y=0
2400000 END
```

- `REQ`: request `n`, index `i`, `op`, `x`, `y` um. `ANS`: answer `n`, `st=` `done`/`refused`/`fault`, `x`, `y` um.
- `DIR`, `EN`: direction/enable change. `STEP`: rising edge; `en=1` moved, `en=0` ENABLE low.
- `LOST`: lost step, reason start, speed, accel or stop, `back=1` abrupt stop. `GIVEUP`: three requests unanswered in a row. Level 2 adds `SWITCH`, `SLIP`, `STOP`.
- `LOAD`: instructions the processor has executed and its million instructions a second, one line right after the first `REQ` and one right before `END`; `idle` uses the two lines.
- `STAMP` every 100 ms, `END`: bench clock; an absent planned line voids the run.

## What the twin cannot see

The twin cannot see stepper torque, resonance, microstep current, winding heat, supply ramps, belt elasticity beyond the drawn slip, switch bounce beyond the drawn 2 ms, or a rotor's detent or holding torque.

## Where to start

1. Write the five pure functions in `src/ss_pure.c`; run `bash firmware/tests/run.sh`. Turns `host-tests` green and lets checks run.
2. In `src/slidestage.c`, `ss_start` sets TIM2 at 1 us; answer refused and zero moves. Turns `answers`, `soft-limit` green.
3. Add the timer step loop: DIR before first pulse, ENABLE high, intervals from `ss_move_shape` and `ss_interval_us`, pause before reversal. Turns `position`, `reported`, `no-loss`, `enable`, `pause`, `deadline` and `idle` green: 25 of 25.
