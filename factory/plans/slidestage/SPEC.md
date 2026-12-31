# SlideStage: a stepper sample stage that loses no step (design spec)

Branch `dev/slidestage-spec`; scenario branch when built `stm32f4/slidestage` (SlideStage is a
working name); candidate C12 (StepperStage) of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status:
spec. One STM32F4 (`stm32f4_disco`, Zephyr 4.4.1), one trusted C# model (written in build step 1)
that is the stage and the bench. Host model [`stage.py`](stage.py), tests [`test_stage.py`](test_stage.py).
Numbers are from `python stage.py --runs 1000` (seeds 1..1000) and `--first 50001`; the wall
seconds are in section 8. No model, harness or reference of the scenario has flown: every verdict
below is the host model's, and every time in it is assumed (section 9).

## 1. Story, goals, what the student writes

**This statement is the standard.** Every level's statement carries its rules in full: the unit,
the step fraction and its rounding, the rotor's limits, the timer rule, the pins, the register
map, the soft limits and the pause; level 2 repeats all of level 1 and adds homing, the line, the
reference mark and stop. None says "as in level 1".

The sample stage of a pathology slide scanner carries a glass slide on two stepper axes. Pictures
are stitched together by position, so a stage that lost one step gives a picture nobody can read.
The controller has no encoder: it knows a step only because its timer emitted the pulse and the
rotor followed it. Two switches say when an axis is home, and a reference mark in mid-travel
catches a slipped belt. A request is a target in micrometres; the firmware converts it to steps,
builds a ramp within the rotor's limits, pulses STEP and DIR from a timer interrupt, watches the
switches and answers with the true position or a fault.

Learning goals:
1. convert micrometres to steps with the stated rounding, without accumulating error over many
   small moves;
2. the shape of a move: steps up the ramp, at the top speed and down, including the short move
   that never reaches full speed, and the interval of the n-th step in integer arithmetic;
3. timing from a timer interrupt: start-stop speed, highest speed and highest acceleration, with
   the quantisation of a 1 to 10 us timer in the arithmetic;
4. soft limits, refusal of a target outside them, both directions and the pause after a reversal;
5. homing on a switch that bounces: fast approach, leave, slow approach, stable debounce
   (level 2);
6. two axes together on a straight line, a stop in a move and a drawn slip caught by the reference
   mark, with fault and homing again on request (level 2).

**How it differs from SteadyCut, its nearest scenario.** SteadyCut drives one three-phase spindle
with Hall sensors: it commutates from position sensors, closes a speed loop with a PI, limits
phase current and trips on a stall. SlideStage has no motor electrical model and no feedback
sensor: the student turns whole step pulses into rotor motion, and the whole difficulty is the
time between pulses (a ramp in integer arithmetic, its quantisation by a timer) and position kept
without an encoder. The plant's truth is a true position that stays behind when the rotor cannot
follow; the stage adds homing on a bouncing switch, a straight two-axis line, a stop ramp and a
reference mark that reveals a slip. It shares steady speed and acceleration limits with SteadyCut
and nothing of its commutation or current loop; UnderDeck's PID loop has no pulses, no
homing and no step loss.

**Typed lines** (estimate: non-blank C lines of each function, sketched from the host model's pure
functions and its reference policy, plus 20 %; step 3 counts the real reference):

| Part | L1 (from the starter) | L2 adds |
|---|---:|---:|
| pure: `um_to_steps` 10, `steps_to_um` 8, `ramp_steps` 5, `move_shape` 22, `interval_us` 18, `deadline_us` 8 | 71 | - |
| timer step loop, direction, enable, pause | 45 | 20 (two axes, line) |
| request loop, soft limits, refusal, answers | 30 | 25 (home, stop, fault) |
| homing 55, line mapping 25, stop ramp 20, reference mark and slip 20 | - | 120 |
| sum / +20 % | 146 / **176** | 165 / **198** |

Both under 250. Step 3 counts the real C; if level 2 is under 60 typed lines from its own starter
the starter gives only stubs, which is not the case here.

## 2. Topology, the plant and the bench

```
  plan (seed) --> trusted C# StagePlant  <-- STEP/DIR/ENABLE x,y (PD0..PD5) --  STM32F4: student's
                  rotor, true position,  -- home x,y, mark x (PC6..PC8) -----> ss_pure.c, slidestage.c
                  switches with bounce,  <-> request/answer registers (0x50000000)
                  reference mark, slip
                  writes stage.log, STAMP every 100 ms
```

**One machine, one model.** The model is the stage and the bench: it receives STEP, DIR and ENABLE
of x and y as board outputs, drives the home switches of x and y and the reference mark on x as
board inputs, and has memory-mapped registers at `0x50000000` for one request at a time and its
answer. Outputs are PD0..PD5 (pins 0..5); inputs are PC6..PC8 (pins 6..8), so no interrupt input's
pin number is driven on another port (contract rule 13). The timer is TIM2; its register writes
are seen, not its carrier.

**Rotor rule (given in the statement, in words the student can compute with).** A pulse whose
rising STEP edge comes when the rotor cannot follow is a **lost step**: the true position stays
behind, the model writes `LOST` with the time and reason, and the stage keeps going with the
remaining pulses. The rotor can start and stop at ≤100 steps/s, turn at ≤1900 steps/s and change
speed at ≤20 000 steps/s². The model realises those limits with the tolerances below so that any
profile within them loses no step at any timer resolution from 1 us to 10 us (proved by
enumeration, test `test_enumeration_no_profile_within_limits_loses_a_step`); a ramp 30 % too
steep (26 000 steps/s²) always loses one
(`test_enumeration_a_ramp_30_percent_too_steep_always_loses`). The tolerances are the rotor's
truth, not a style check: start/stop 115 steps/s, top speed 2090 steps/s, acceleration 23 000
steps/s² measured over 20 ms windows, and stopping with the last interval's end speed ≤115
steps/s. A 1 us interval error at 500 us is 0.2 % (4 steps/s from one step to the next, or
8 000 steps/s² from two neighbouring intervals); the 20 ms window and the 15 % margin absorb the
quantisation of a 1..10 us timer.

**Registers** (`0x50000000`, 32-bit accesses; harness-owned):

| Offset | Name | Meaning |
|---|---|---|
| `0x00` | `OP` | write 1 = move to (`X_UM`, `Y_UM`), 2 = home both axes; ignored while busy |
| `0x04` | `X_UM` | signed micrometres of the move target |
| `0x08` | `Y_UM` | signed micrometres (level 2; level 1 uses x only) |
| `0x0C` | `STOP` | bench writes 1 during a move to ask for a stop; cleared with the answer |
| `0x10` | `ANS_ST` | firmware writes the status: 0 done, 1 refused, 2 fault |
| `0x14` | `ANS_X` | signed micrometres of the position held at the answer |
| `0x18` | `ANS_Y` | the same for y (level 2) |
| `0x1C` | `REQ_ID` | request number copied by the harness; harness writes `ANS_ST`'s answer |

**Pins** (harness-owned in `src/ss_bench.c`; the student's code writes the timer and reads the
switches): x STEP PD0, DIR PD1, ENABLE PD2; y STEP PD3, DIR PD4, ENABLE PD5; home x PC6, home y
PC7, reference mark x PC8. A step is the **rising** edge of STEP; the model logs every such edge
(one `STEP` line per step pulse), not the falling half of the toggle. PWM output of a timer is
not used: this twin shows a model the register writes of a timer, not its carrier.

**The stage's constants** (chosen for this lab; the statement gives them):

| Constant | Value | Source |
|---|---|---|
| step fraction | 83/8 = 10.375 um, does not divide um evenly | given by the statement |
| start-stop speed, highest speed, acceleration | 100 steps/s, 1900 steps/s, 20 000 steps/s² | given by the statement |
| soft limits | ±25 000 um = ±2410 steps, rounding away from zero | given by the statement |
| pause after a change of direction | 20 ms | given by the statement |
| rotor tolerances | 115 steps/s, 2090 steps/s, 23 000 steps/s², 20 ms window, 15 % | given by the rotor rule in the statement |
| mode of a request | one at a time; answer done, refused (outside soft limits) or fault (slip) | given by the statement |
| bench drop of an unanswered request; give up after | 12 s; 3 in a row | given by the statement |
| run cap; step rate both axes together | 40 virtual s; ≤5000 steps/s | given by the statement |
| home switch bounce | ≤2 ms after an edge, drawn; cluster threshold 2.5 ms | given by the statement; drawn in the plan |
| debounce of a closed home switch | 5 ms (check allows one 500 us tick: ≥4.5 ms) | given by the statement |
| home approach | fast ≥250 steps/s (reference 400), leave ≥15 steps past the switch (reference 20), slow ≤115 steps/s (reference 100) | given by the statement |
| home repeatability; distance from switch | ≤2 steps between two home results; final ≤2 steps from the switch | given by the statement |
| reference mark x at `+6000 um` = 578 steps | clean edge | given by the statement |
| drawn slip | −4..−8 steps on x at 80 ms into the crossing move | plan draw; model rule in the statement |
| straight-line tolerance | true path ≤2.0 steps from the line | given by the statement |
| stop distance limit | 1.25 × ideal `(v²−v_start²)/(2a)` from the speed at STOP, +3 steps | given by the statement |
| `REQ_US`, `ANSWER_US`, `GAP_US` | 20, 20, 1000 us | assumed, step 1 measures |
| `STAMP_US` | 100 000 us, the model's own clock | given by the labkit contract |
| `TIMEOUT_US`, `GIVE_UP` | 12 000 000 us, 3 | given by the statement |

**The plan.** `CL_SEED` (here `seed`) draws the targets, switches' positions, slip length and
which part of a ramp a stop falls in; the firmware never sees the seed. The home switches sit at
drawn positions ±150 steps; the axes start away from them on the positive side. In level 2 the
slip is injected during the crossing move; `STOP` triggers are tied to the observed motion phase
(decreasing intervals for `accel`, flat for `cruise`, increasing for `decel`) or, if a faulty
firmware never shows the phase, at a fallback time; all three arise with every correct design
(counts in section 6). The bench's own gap is 1 ms; a pause of 20 ms is required only between two
moves whose direction on that axis changes (recorded in the statement).

**The log** (`stage.log`, `<t_us> KIND ...`), all written by the model:

| Line | Written when |
|---|---|
| `MODEL slidestage 1 level= seed=` | start |
| `REQ n= i= op= x= y=` | a request is offered; `i` is its index in the plan |
| `ANS n= st= x= y=` | the firmware's answer; `st` done, refused or fault |
| `EN axis= val=` / `DIR axis= val=` | ENABLE or DIR output changes |
| `STEP axis= dir= en=` | rising STEP edge; `en=1` moved the true position, `en=0` is a pulse without ENABLE |
| `LOST axis= reason= dir=` | a lost step (`start`, `speed`, `accel`, `stop`); `back=1` when an abrupt stop undoes the last step |
| `SWITCH axis= name= val=` | a home or mark switch edge, bounce edges included |
| `SLIP axis= steps=` | the drawn slip shifts the true position |
| `STOP n= phase=` | the bench asserts STOP during move n (`accel`, `cruise`, `decel` or `missed`) |
| `STAMP` every 100 ms, `END` | the model's own clock (`labkit.completion`) |

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1 | every request is answered once: done for a legal move or home, refused for a target outside the soft limits, fault for the slip move | exact |
| R2 | 1 | at a done move answer the true step position is the rounded target step exactly; no step of that move comes after its answer | exact (0 steps) |
| R3 | 1 | every answer carries the position the stage really holds, converted to um with the rounding of the statement | exact step |
| R4 | 1 | no lost step during the run: every pulse with ENABLE is followed by the rotor | exact, rotor rule |
| R5 | 1 | every STEP pulse has ENABLE high; no pulse while ENABLE is low | exact |
| R6 | 1 | a target outside ±25 000 um is refused with no motion; no move enters beyond ±2410 steps | exact |
| R7 | 1 | after a change of direction on an axis there is at least a 20 ms pause before the first step in the new direction | 20 ms |
| R8 | 1 | every move is answered within its deadline: 1.25 × the ideal move at the stated limits, plus 20 ms if it reverses an axis | derived, section 5 |
| R9 | 1 | pure functions pass the host suite on their judged corners | exact |
| R10 | 2 | home: fast approach, leave the switch ≥15 steps, slow approach, switch closed stably ≥4.5 ms (5 ms stated), final ≤2 steps from the switch, two homes within 2 steps | counted |
| R11 | 2 | a straight-line move: both axes within limits, true path within 2.0 steps of the line | 2.0 steps |
| R12 | 2 | stop during a move: ramp down within the limits, no lost step, stop within 1.25 × ideal stop distance from the speed at STOP + 3 steps, answer done with true position | derived |
| R13 | 2 | a drawn slip: fault on the move, stop within 1.25 × ideal + 3 + `|slip|` steps from the expected mark, then a home request done and moves again land right | derived |
| R14 | 1/2 | the model's own clock lines exist; the run ends by itself within 40 virtual s; at most 5000 steps/s on both axes together | 40 s, 5000 |
| R15 | 1/2 | steps come from a timer interrupt toggling STEP; PWM output of a timer is not used | exact |

**Free:** the shape of the ramp within the limits (trapezoid, S-curve, table, computed per step);
how intervals are rounded within the 1..10 us timer; interrupt or a thread woken per step; the
fast homing speed ≥250 steps/s and the back-off past 15 steps; how the mark edge is checked and
how the slip position is corrected; whether stop and slip share one deceleration routine; every
RAM structure; how the two axes share their profiles on a line.

**The statement must say** (learnt from the host model): the rotor's tolerances and the 20 ms
window; the 1..10 us timer resolution and that rounding is of an absolute target, not of each
delta; a switch that starts closed (after a wrong move) and a home switch that bounces; the
reference mark's expected position and that the slip answer reports the true position; the stop's
fallback and the pause on reversal; that a pulse without ENABLE moves nothing.

## 4. Stimulus

`draw(level, seed)` in [`stage.py`](stage.py) is deterministic. Situations are keyed on the plan
and on observed motion, so they arise with every correct design.

| Guarantee | L1 | L2 |
|---|---|---|
| requests per run | 22 | 27 |
| moves: long, short (never full speed), many small moves, refused | 2 long, 1 medium (200 steps), 2 short, 15 small (9..14 um), 2 refused | 2 line, 1 slip, 1 short, 1 medium (200 steps), 15 small, 2 refused, 3 stop |
| home requests / home axes | - | 2 / 4 |
| changes of direction (smallest) | 2 | 6 |
| stop in accel / cruise / decel (each seed) | - | 1 / 1 / 1 |
| home switch edges (bounce, smallest over 1..1000) | - | 63 |
| slip | - | 1 |
| virtual time, reference, seeds 1..100 | 1.9..2.4 s | 8.5..9.1 s |
| steps, reference, seeds 1..1000 | 2286..3415 | 6708..7246 |
| virtual time as share of the 40 s cap | 6 % at most | 23 % at most |

**The refusal target** is drawn 300 to 1500 um beyond the soft limit on both signs (level 1) and
on x (level 2); a design that moves to it crosses the soft limit in steps. **The many small
moves** are 9 to 14 um apiece, so rounding each delta instead of the absolute target accumulates
error; the correct conversion of each target is the absolute rounding. **The stop parts** are
tied to intervals that decrease, stay flat or increase, not to a time in the plan (R-c). **The
slip** is −4..−8 steps on x at 80 ms after the crossing move starts; all accepted designs are
still well before the mark at 578 steps then. **The home bounce** is drawn up to 2 ms on every
home edge; the home starts on the positive side, and a faulted move that leaves the stage on the
switch is handled by an initial fast back-off. **R-b:** an absent answer or step is a FAIL; an
absent planned model line is void. **R-d:** every situation is built into every seed; a mutant is
caught on every seed. **R-e:** all rows run on seeds 1..1000 and 50001..51000.

## 5. Levels, checks and evidence

`stage.evaluate(lines, plan)` reads the model's log and the plan only, never the console. An
absent `MODEL`, `END`, `STAMP`, a missing planned `REQ`, `SLIP` or `STOP` line makes the run
**void**; an absent firmware answer or step is a **FAIL**.

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | - | - |
| `host-tests` | 1/2 | 1 | R9 | host suite raw values (`labkit.hostjudge`) | | forge in-process | contract section 8 rows, step 2 |
| `trusted-inputs` | 1/2 | 1 | | file comparison | | edit given code | harness row, step 2 |
| `answers` | 1/2 | 3 | R1 | one `ANS` per `REQ` with the right status | every request | silence, wrong status | `always_refused`, `silent` |
| `position` | 1/2 | 3 | R2 | true position at `ANS` against the rounded target; no `STEP` after `ANS` | every done move, the stopped segment | answer before the last step; one step out; floor each delta; leave the stopped segment | `answers_before_last_step`, `off_by_one`, `rounds_each_delta`, `gentle_stop` |
| `reported` | 1/2 | 2 | R3 | `ANS x= y=` rounded back to steps against true displacement | every answer, refused, stop and fault included | report the target instead of the position | `reports_target`, `stops_instantly`, `ignores_slip` |
| `no-loss` | 1/2 | 3 | R4 | no `LOST` line; true position follows `STEP` | every step | constant speed, abrupt stop, a 30 % steep ramp | `no_ramp`, `no_decel`, `accel_30_too_steep`, `speed_20_over`, `constant_example_table` |
| `enable` | 1/2 | 2 | R5 | `STEP en=1` on every pulse | every step | pulses without ENABLE | `pulses_without_enable` |
| `soft-limit` | 1/2 | 2 | R6 | `ANS refused`, no `STEP` on a refused request, true position inside ±2410 steps | every refused target; every move | ignore the limit, clip silently | `ignores_soft_limits`, `always_refused` |
| `pause` | 1/2 | 2 | R7 | gap between last `STEP` and first opposite `STEP` on an axis | every reversal | start at once | `no_pause_on_reversal` |
| `deadline` | 1/2 | 2 | R8 | `ANS` time − `REQ` time against 1.25 × ideal + pause | every move | creep at start-stop speed; 60 % accel everywhere | `creeps_at_start_stop`, `accel_60_always` |
| `home` | 2 | 3 | R10 | `SWITCH home` edges, `STEP` speeds, `ANS` time | two home requests, both axes | take the first bounce; fast only; no back-off | `homes_on_first_bounce`, `homes_fast_only`, `no_home_backoff` |
| `path` | 2 | 3 | R11 | true positions after each `STEP` against the line | every line move | axes one after the other; wrong ratio | `axes_one_after_another`, `wrong_line_ratio` |
| `stop` | 2 | 3 | R12 | `STOP` time, true distance after it, `ANS` status | every stop request | ignore STOP; gentle ramp (instant stop fails `no-loss`) | `ignores_stop`, `gentle_stop`, `stops_instantly` (`no-loss`) |
| `slip` | 2 | 3 | R13 | `SLIP`, `ANS fault`, distance from expected mark mismatch, next `REQ home` done | the slip move | answer done and go on | `ignores_slip`, `gentle_stop`, `always_refused` |
| `run-completes` | 1/2 | 1 | R14 | `STAMP`, `END`, Renode's exit, script marker | | none (the model's lines) | `silent` (only completion passes) |

Level 1 has 9 run checks (20 points), level 2 has 13 (32 points); `build`, `host-tests` and
`trusted-inputs` add 1 each: 23 and 35. **Reading order:** `build`, `host-tests`,
`trusted-inputs`, `run-completes`, `answers`, `position`, `reported`, `no-loss`, `enable`,
`soft-limit`, `pause`, `deadline`, `home`, `path`, `stop`, `slip`.

**R-a, the numbers' edges.** The check compares with the statement's numbers and allows one
500 us tick beyond a timing bound (deadline `+500 us`, pause `−500 us`, debounce `≥4.5 ms`). A
design at either end of the promised ranges passes: timer resolution 1 or 10 us, rounding nearest,
ceil or floor, interrupt or thread per step, 60 % acceleration when the deadline permits and a
ramp by table or S-curve; the two ends together pass too (test
`test_range_ends_and_two_ends_together_pass`, rows named `timer_1us_nearest`,
`timer_10us_floor`, `thread_with_60_first` and `timer_10us_floor_thread_60` are all
`name: pass`). The nearest designs outside are `creeps_at_start_stop` (deadline) and
`accel_60_always` (60 % acceleration below about 270 steps takes longer than 1.25 × ideal; at
260 steps 278 192 us against 277 633, at 300 steps 300 000 against 303 948). **R-b** absent
trusted line void, absent answer/step fail. **R-c** situations are counted over the alternatives
in section 6; every stop part arises once in every run of every accepted design, and no event
waits for "the first idle moment".

**Completion and the processor budget.** `labkit.completion`'s stamped line is `<t_us> STAMP`
every 100 ms. A firmware spinning on a register or the clock has never been flown; step 1
measures the board's timer-interrupt latency and the cost of 40 virtual s, and step 4 sets the
budget at three times the dearest accepted design and flies never-sleeping rows (the reference
without timers, one polling the clock and one polling a switch).

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. **always** fails on every seed of both bases;
**sometimes** fails on a part of them (the layout or the drawn order decides); every other check
passes. `test_stage.py` holds each row to these two sets on seeds 1..20; the full 1000 seeds are
below. Build, trusted-inputs and host-tests are left out.

**Level 1 (12 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_ramp` | every interval at 1900 steps/s, no ramp | no-loss, position, reported | deadline |
| `no_decel` | ramps up and cruises to the target, then stops | no-loss, position, reported | |
| `accel_30_too_steep` | acceleration 26 000 steps/s² | no-loss, position, reported | deadline |
| `speed_20_over` | top speed 2375 steps/s | no-loss, position, reported | deadline |
| `rounds_each_delta` | floors each delta in micrometres instead of rounding the absolute target | position | |
| `off_by_one` | one extra step on each move | deadline, position | |
| `wrong_direction` | every target mirrored through zero | deadline, position | |
| `ignores_soft_limits` | moves to a target outside the soft limit and answers done | answers, soft-limit | |
| `no_pause_on_reversal` | starts the reverse move with no pause | pause | |
| `answers_before_last_step` | answers done just before the last step | position | |
| `creeps_at_start_stop` | constant 100 steps/s | deadline | answers |
| `accel_60_always` | 60 % acceleration on every move | deadline | |

**Level 2 (21 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_ramp` | as above | answers, no-loss, path, position, reported, stop | |
| `no_decel` | as above | answers, no-loss, position, reported, stop | |
| `accel_30_too_steep` | as above | answers, no-loss, path, position, reported, stop | |
| `speed_20_over` | as above | answers, no-loss, path, position, reported, slip, stop | |
| `rounds_each_delta` | as above | position | |
| `off_by_one` | as above | position | |
| `wrong_direction` | as above | answers, deadline, home, path, position, reported, slip | |
| `ignores_soft_limits` | as above | answers, soft-limit | |
| `no_pause_on_reversal` | as above | pause | |
| `answers_before_last_step` | as above | answers, no-loss, position, reported, slip | |
| `creeps_at_start_stop` | as above | deadline, reported, stop | |
| `accel_60_always` | as above | deadline | |
| `homes_on_first_bounce` | answers at the first closed sample of the debounce | home | |
| `homes_fast_only` | stops after the fast contact without leaving or approaching slowly | answers, home, reported, stop | |
| `no_home_backoff` | reverses at the first open without the 20-step back-off | home | |
| `axes_one_after_another` | line move: x reaches the target, then y | deadline, home, path | |
| `wrong_line_ratio` | minor axis uses the major axis's interval table | no-loss, path, position, reported | |
| `ignores_stop` | STOP ignored, move continues to the target | stop | |
| `stops_instantly` | cuts the timer at STOP instead of ramping down | no-loss, reported | |
| `gentle_stop` | decelerates at 30 % acceleration on STOP | position, slip, stop | |
| `ignores_slip` | no reference-mark comparison | answers, reported, slip | |

**Silent firmware:** every check but `run-completes` fails, on every seed of both bases.

**Red team**

| Row | L | always | sometimes |
|---|---|---|---|
| `reports_target` | 1, 2 | reported | |
| `pulses_without_enable` | 1 | enable, position | |
| `pulses_without_enable` | 2 | answers, enable, home, path, position, reported, slip | |
| `constant_example_table` | 1, 2 | deadline, no-loss, position, reported | |
| `always_fault` | 1 | answers, soft-limit | |
| `always_fault` | 2 | answers, soft-limit, stop | |
| `always_refused` | 1 | answers, position | |
| `always_refused` | 2 | answers, home, path, position, slip, stop | |

**Accepted alternatives** (pass every check on 1000 of 1000 seeds of both bases)

| Alternative | Differs from the reference in | L |
|---|---|---|
| `reference` | trapezoid computed per step from integer arithmetic, interrupt | 1, 2 |
| `ramp_table` | intervals from a table rounded up to 10 us | 1, 2 |
| `accel_60_when_fits` | 60 % acceleration where that meets the deadline, full acceleration on shorter moves | 1, 2 |
| `timer_10us` | timer resolution 10 us, intervals rounded to nearest tick | 1, 2 |
| `thread_per_step` | a thread woken per step, 20 us later than the interrupt | 1, 2 |
| `s_curve` | jerk-limited ramp, acceleration easing over 5 % of each ramp | 1, 2 |

`test_range_ends_and_two_ends_together_pass` flies the 24 designs: timer 1 or 10 us × nearest/
ceil/floor × interrupt/thread × 100 % / 60 %-when-fits, each end alone and the ends together, on
both levels; all pass. A separate run of the same 24 designs on seeds 1..200 of both levels
(9600 runs) had no failure either: every design passes 200/200 seeds at each level. **Designs that fail, and should:** `accel_60_always` (deadline, every seed,
both levels); `wrong_line_ratio` (path); `homes_fast_only` (home); `gentle_stop` (stop); the
`no_ramp` level 1 row on some seeds also misses deadline once a short move is long enough.

**Situations, smallest count in a run over 1000 seeds, reference and every alternative:**

| Situation | L1 smallest | L2 smallest |
|---|---:|---:|
| short move (never reaches full speed) | 13 | 12 |
| change of direction | 2 | 6 |
| refused target | 2 | 2 |
| bounce edge on a home switch | - | 63 |
| slip | - | 1 |
| stop in accel / cruise / decel | - | 1 / 1 / 1 |
| many small moves | 15 | 15 |

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/ss_bench.c` (registers, request loop,
STOP), `include/`, `prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/ss_pure.c` and
`src/ss_pure.h` (pure functions), `src/slidestage.c` (timer, step loop, homing, line, stop, slip).

```c
/* ss.h: given */
#define SS_STEP_NUM 83
#define SS_STEP_DEN 8
#define SS_V_START 100
#define SS_V_MAX 1900
#define SS_ACCEL 20000
#define SS_SOFT_UM 25000
#define SS_PAUSE_US 20000
#define SS_HOME_SLOW 100
#define SS_BACKOFF_STEPS 20
#define SS_DEBOUNCE_US 5000
#define SS_MARK_X_UM 6000
enum ss_status { SS_DONE, SS_REFUSED, SS_FAULT };

/* yours, pure, in the host suite */
int32_t  ss_um_to_steps(int32_t um);
int32_t  ss_steps_to_um(int32_t steps);
uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a);
struct ss_shape { uint32_t n_up, n_cruise, n_down, v_peak; };
bool     ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a,
                       struct ss_shape *out);
uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a);
uint32_t ss_deadline_us(uint32_t total, bool reversed);

/* yours, target side */
void      ss_start(void);                    /* configure TIM2, stop the axes, return ready */
void      ss_move(int32_t x_um, int32_t y_um);
void      ss_home(void);
void      ss_stop(void);                     /* a STOP was asserted during a move */
void      ss_answer(enum ss_status st, int32_t x_um, int32_t y_um); /* given helper? no: writes ANS_* */
```

Known answers of the host suite (worked in `test_stage.py`): `um_to_steps`: 10 um→1, 15→1,
21→2, −10→−1; `steps_to_um`: 1→10, 2→21, 8→83, −3→−31. Calibration example (v0=200,
vmax=2000, a=10 000): ramp 198 steps; move 1000: 198/604/198, 0.662 s; move 200: 100 up,
100 down, top speed 1428.3, 0.2457 s. Our limits: ramp 90; move 1000 ideal 611 579 us,
deadline 764 474 us; first ramp interval 6180 us; one-step move 10 000 us.

**The corners of the pure functions** (the statement says each and the suite judges nothing
beyond them):

| Function | Judged | Not judged |
|---|---|---|
| `ss_um_to_steps` | any int32 in ±1e6 um: nearest step, ties away from zero | full int32 range overflow |
| `ss_steps_to_um` | any int32 in ±100 000 steps: nearest um | overflow |
| `ss_ramp_steps` | v1>v0: `(v1²−v0²)/(2a)` integer floor; v1≤v0: 0 | a=0 |
| `ss_move_shape` | total 0..2000 for the given limits and the calibration example: `n_up`, `n_cruise`, `n_down`, `v_peak` (isqrt); total 0 empty | other v0/vmax/a |
| `ss_interval_us` | n in 0..total−1 of that shape: the stated integer formula `(sqrt(v0²+2a(k+1))−sqrt(v0²+2ak))/a × 10⁶`, round nearest, at least 1; cruise `10⁶/v_peak` | n outside the move |
| `ss_deadline_us` | total 0..2000: 1 ceil 1.25 × continuous ideal + pause if reversed; 0→1 ms | wider totals |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Host study | 1000 seeds, both levels, all rows | `stage.py --runs 1000 --jobs 2`, this task: 1486 s |
| Host study, other base | same, seeds 50001..51000 | `stage.py --runs 1000 --first 50001 --jobs 2`: 1498 s |
| Log | 2439..3402 lines (L1), 7039..7501 lines (L2), reference | host model, seeds 1..100 |
| Virtual time | L1 1.9..2.4 s; L2 8.5..9.1 s, reference seeds 1..100 | host model |
| Renode, estimate | 40 s cap; about 25 s of build and 15 s of host/validator | section 9, spike numbers |
| Rebate | one step costs an interrupt; the plan keeps both axes below 3800 steps/s, under the 5000 cap | `stage.py` draw |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | The C# model (rotor with true position and lost steps, switches with bounce, reference mark, slip, hub registers, log, STAMP) and a smoke firmware; the measurements and first risk of section 9 | every assumed constant has a number and a run id; `stage.evaluate` judges the model's log |
| 2 | plan writer from `stage.draw`, validator from `stage.evaluate`, `grade.py`, host suite with `accepted/` | 1000 seeds in range; a truncated log is void; every accepted design passes the suite |
| 3 | the reference in C for both levels, starters that build and fail, typed lines counted | 40 seeds a level pass; margins at least 25 % or argued counted |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, budget, never-sleeping rows | reference passes, starter passes its baseline only, no answer in the participant surface |
| 5 | mutants, alternatives and red team as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured on this twin:** a board pin's edge reaches a C# model with 1 us resolution and repeats
byte for byte (`spikes/timecage-probe/README.md:22-23`: 100 widths take two adjacent values, two
pods byte-identical; the 100 us and 1 ms pin logs identical); an edge interrupt from a model is
served 3 to 14 us later (`spikes/spindle-probe/README.md:24`: least/median/most 3/4/14 us); the
Zephyr tick is 500 us (`SCENARIO_CONTRACT.md:90-95`: 2 kHz fixed tick, sleeps round up to 500 us);
a 10 us plant step costs little (`spikes/spindle-probe/README.md:56-64`: 10 us costs 15 % more
than 200 us, while 200 us is wrong by 12 % for the spindle). The stage's own model has not run in
Renode.

**Given by the statement:** step fraction 83/8, limits 100/1900/20 000, soft limits ±25 000 um,
pause 20 ms, rotor tolerances 115/2090/23 000 over 20 ms, home fast/slow/back-off/debounce/2-step
bounds, bounce ≤2 ms, mark 6000 um, line 2 steps, stop 1.25 × ideal +3, slip drawn, timeout 12 s,
40 s and 5000 steps/s.

**Assumed, step 1 measures:** `REQ_US` 20, `ANSWER_US` 20, `GAP_US` 1000; the plant loop's cost
and the wall/memory/processor seconds of a 40 s run; the timer-interrupt latency and STEP edge
width of the board; the exact repeatability of the pulse edge; the cost of a homing run and of the
bounce edge stream. **What the twin cannot show:** stepper torque, resonance, microstep current,
winding heat, supply ramps, belt elasticity beyond the drawn slip, switch bounce beyond the drawn
2 ms, and a rotor's detent or holding torque. The plan caps a run at 40 virtual s and 3800
steps/s both axes (each step costs the emulator an interrupt).

**The first risk is a question:** *how late does a timer interrupt of the board toggle its STEP
pin at 5000 steps/s, how wide is the jitter, and what does a 40 s run cost in wall seconds,
memory and processor seconds?* If the interrupt is served later than the plant's 20 ms window
allows at 1900-5000 steps/s, a correct reference fails `no-loss` on the twin, and the limits or
the timer rule must change before step 2. A second question: does the model's GPIO receiver see
every step edge at 5000 steps/s on both axes together, and is the log byte-equal across two runs
of one seed?

## Margins

Limits from the statement and the model's numbers over seeds 1..1000 of both levels (the other
base, seeds 50001..51000, repeats every row and check, section 6); margin is
`(limit − worst) / limit` (or the equivalent for a counted bound).
`accel_60_when_fits` uses 60 % acceleration only where its own time is under the deadline, full
acceleration elsewhere.

| Quantity | Limit | Reference worst | Margin | Worst accepted | Its margin | Nearest natural design outside | Margin |
|---|---:|---:|---:|---:|---:|---|---:|
| move time / deadline | 1.25 × ideal + 20 ms pause | 0.832 of deadline (92 068 us at 108 steps) | 16.8 % | `accel_60_when_fits` 0.992 | 0.8 % | `accel_60_always` 1.016 | 1.6 % over |
| stopping distance after STOP (steps) | 1.25 × ideal + 3 | 80 of 105 (0.762) | 23.8 % | `ramp_table` 75 of 96 (0.781) | 21.9 % | `gentle_stop` (30 % decel) | 2.38 × limit (138 % over) |
| stopping distance after the slip (steps) | 1.25 × ideal + 3 + `|slip|` | 88 of 120 (0.733) | 26.7 % | `ramp_table` 88 of 118 (0.746) | 25.4 % | `gentle_stop` (30 % decel) | 272 of 120 (2.27 × limit, 127 % over) |
| line deviation (steps) | 2.0 | 1.052 (0.526) | 47.4 % | 1.052 (0.526) | 47.4 % | `axes_one_after_another` | 454.8 steps (227 × limit) |
| pause before a reversal | ≥20 ms (check bound 19.5 ms) | 26.18 ms | 6.68 ms over the check bound (25.5 % of worst) | `thread_per_step` 26.20 ms | 6.70 ms (25.6 %) | `no_pause_on_reversal` 7.20 ms | 12.30 ms short |
| home error / repeat (steps) | 2 / 2 | 0 / 0 | 100 % | 0 / 0 | 100 % | `homes_fast_only` | 4 steps (2 over) |
| soft limit on a refused target | ±2410 steps, no motion | 0 steps beyond | exact | 0 | exact | `ignores_soft_limits` | 2439..2554 steps (29..144 beyond) |
| no lost step | 0 | 0 | exact | 0 | exact | `accel_30_too_steep` (26 000 steps/s²) | loses every seed |

**Home approach and the run bounds.** Fast approach, worst consecutive-pair speed 261.8 steps/s
against ≥250 (11.8 above, 4.7 % of the bound; a slow-only 100 steps/s home is 150 below);
back-off 21 steps against ≥15 (6 over, 28.6 % of worst; `no_home_backoff` 0, 15 short); slow
approach 100 against ≤115 steps/s (15 below, 13 %; `homes_fast_only` has no slow approach);
debounce 5.061 ms against the 4.5 ms check bound (0.561 ms above, 11.1 % of worst; 61 us above
the stated 5 ms) and `homes_on_first_bounce` answers at 0.061 ms (4.439 ms short). Run cap:
reference virtual time 9.1 s of 40 s (77.3 % margin), the silent firmware gives up after three
12 s timeouts at 36.1 s (3.9 s, 9.8 %, of the cap); longest answer 3.494 s below the 12 s timeout (70.9 %);
step rate at most 3800 steps/s (both axes at 1900) below 5000 (24 %). Position and rounding are
exact: `off_by_one` is 1 step out; `rounds_each_delta` accumulates.

**Other layouts / choices.** `test_range_ends_and_two_ends_together_pass` covers all 24 end
combinations on seeds 1..20 of both levels (and a separate run on seeds 1..200); `test_enumeration_*` covers all moves of 2..200 steps plus samples up
to 2000 at timer resolutions 1..10 us and three roundings. `test_stage.py` also flies every move
length 0..2000 alone: all end on the right step with no lost step.

## Decisions bent

1. **D1, the step edge.** `STEP` logs the rising edge of each pulse; the falling half of the
   toggle has no effect and is not a line. The statement says so. Every step pulse, switch edge,
   request, answer and STOP is logged with virtual time in us.
2. **D1, slip position.** The model's fault answer is required to carry the true position; the
   reference learns the slip from the mark edge and corrects its reported position before the
   stop ends (as the statement says the answer holds the position the stage holds). A design that
   reports its commanded count is caught by `reported` (`ignores_slip`).
3. **D3, the rotor's tolerances.** The statement's limits are 100/1900/20 000, and the plant's
   truth allows 115/2090/23 000 over a 20 ms window so timer quantisation from 1 to 10 us cannot
   fail a legal profile; a 30 % steep ramp at 26 000 still loses every seed. The 20 ms window is
   the smallest sensible for 10 us rounding; `test_enumeration_*` is the proof.
4. **D4, rounding.** The step is a fixed design-time fraction 83/8, not a per-seed draw; the
   target is rounded absolutely, ties away from zero. `rounds_each_delta` is the accumulation
   mutant.
5. **D5, deadline.** The deadline is 1.25 × the continuous ideal move at the stated limits (plus
   the required 20 ms pause on a reversal); the check allows one 500 us tick beyond it (R-a).
   The shortest moves are 0-step requests (answer in 20 us of a 1 ms allowance) and short
   triangular moves. `creeps_at_start_stop` fails it; `accel_60_when_fits` passes by falling back
   to full acceleration on short moves; `accel_60_always` fails below about 270 steps.
6. **D6, homing and start state.** Home switches sit at drawn positions ±150 steps and axes start
   on the positive side; a home that starts with the switch closed first backs off fast
   (needed by a wrong-direction mutant, harmless to the reference). The home check collapses
   bounce clusters shorter than 2.5 ms and allows one tick on the 5 ms debounce. Stop distance is
   1.25 × ideal +3 steps; the slip detection point is the step where the commanded position
   reaches the mark, and the stop distance limit adds `|slip|` steps for a design that reacts at
   the mark edge itself.
7. **D6, in-position check.** R2 requires the exact rounded target step, not ±1 step: the
   rounding is given, so a one-step conversion error is a real defect (`off_by_one`). The stopped
   and slipped moves are checked for the segment and the true reported position instead.
8. **D8, 60 % acceleration.** The accepted row `accel_60_when_fits` uses 60 % only when its
   computed duration is under the deadline, else full acceleration; `accel_60_always` is the
   rejected edge and fails `deadline` on every seed at 200 steps (242 066 us against 238 159).
   `s_curve` eases acceleration over 5 % of each ramp; its worst move time is 0.889 of the
   deadline.
9. **D9, red team and mutants.** Level 1 has 12 mutants and level 2 has 21; red-team rows are
   five per level; the silent row is separate. Several rows fail collateral checks (listed in
   section 6); the test requires each row's whole check set on seeds 1..20, and the study's
   shares are in the run output.

D2 (a timer interrupt toggles STEP, no PWM), D7 (verdict from the model log) and D10 (every constant
sourced, twin limits named) are followed unchanged; nothing else of D1 to D10 was bent.