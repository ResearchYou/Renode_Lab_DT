# RailLock: a passing-loop interlocking that holds what must not be released (design spec)

Branch `dev/raillock-spec`; scenario branch when built `stm32f4/raillock` (RailLock is a
working name); candidate C11 of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec.
One STM32F4 (`stm32f4_disco`, Zephyr 4.4.1), one trusted C# model (written in build step 1)
that is the yard, the trains and the signaller's desk. Host model [`yard.py`](yard.py), tests
[`test_yard.py`](test_yard.py). Numbers are from `python yard.py --runs 1000 --jobs 2` (seeds
1..1000) and `--runs 1000 --first 50001 --jobs 2`; the wall seconds are in section 8. No
model, harness or reference of the scenario has flown in Renode: every verdict below is the
host model's, and every time in it is assumed (section 9).

## 1. Story, goals, what the student writes

**This statement is the standard.** Every level's statement carries its rules in full: the
yard's six sections, two points, six signals and eight routes, the route table and the
conflict rule, the inputs and outputs, the desk registers, accept/refuse at once, point
drive and its 6 s timeout, the aspect rule, the 100 ms signal and drive limits, the release
rule and cancel of that level, and the host suite's corners. None says "as in level 1".

A single line crosses a passing loop at a small station. A signaller's desk asks for one of
eight routes; the interlocking locks the route, drives and proves the points, clears the
signal only when every point and track circuit is proved, and unlocks each section only
when it may safely be given back. The hard part is not the green lamp: it is what must NOT
be released yet while a train still stands in a section, while a light vehicle makes a track
circuit flicker free, while a train in the approach cannot stop, or while a point machine
has lost correspondence.

Learning goals:
1. the route table and the conflict relation: eight routes, six sections, two points, 14 of
   the 28 different pairs conflicting, and the difference between "not conflicting" and
   "both can be granted now";
2. the pure functions: `conflict`, `points_need`, `admits`, `aspect`, judged by a host
   suite at their stated corners;
3. accept or refuse at once, drive the points, stop the drive on detection, fail a route
   that sees no detection for 6 s and give it back;
4. an aspect that is green only when the route is set, its point is detected in the needed
   position and its sections are free, and goes red within 100 ms of the first section
   being occupied or a point losing detection;
5. level 1: a route is released as a whole only when the train has left it;
6. level 2: release section by section behind the train when it was occupied, is free again
   and the next section is occupied; free counts only after 1 s so a 200..600 ms flicker
   releases nothing; cancel at once with nobody in the approach and with the signal red at
   once plus an 8 s lock with a train there (the train does run past); no drive on points
   that are locked or occupied; grant a request one section earlier than the whole route
   being free when the passed section permits it.

**How it differs from PressGuard and UndaVerde, its nearest scenarios.** PressGuard grades
two channels and telegrams of a press with a safety relay: the firmware's state is its own
sensors and its messages. UndaVerde grades phases that follow the clock and a corridor
synchronisation: the state that decides a phase is time and the neighbouring controller's
lamp. RailLock's state is other things' state — track circuits, point correspondence and
train positions — and its hard part is a release rule: a section may be unlocked only after
the right occupation order, a track circuit that flickers under a light vehicle may not
release, and a route cancelled under an approaching train stays locked for 8 s because the
train may still run past the red signal. It adds point machines (drive, direction and
correspondence, 6 s timeout), eight routes and the conflict table, and a green aspect whose
only proof is detection and free sections.

**Typed lines** (estimate: non-blank C lines of each part, sketched from the host model's
pure functions and its reference policy, plus 20 %; step 3 counts the real reference):

| Part | L1 (from the starter) | L2 adds |
|---|---:|---:|
| pure: `conflict` 10, `points_need` 8, `admits` 6, `aspect` 14 | 38 | - |
| scan loop, input read, desk request/answer, accept/refuse | 50 | 15 (cancel) |
| point drive, stop on detection, 6 s timeout, aspect, 100 ms edges | 42 | 10 |
| route lock, whole-route release, liveness | 30 | - |
| section-by-section release 18, 1 s free debounce 12, cancel 8 s lock 12, point loss 12 | - | 54 |
| sum / +20 % | 160 / **192** | 79 / **95** (full solution 239) |

Level 1 is 38 + 50 + 42 + 30 = 160 typed lines, 192 with 20 % headroom, against 250.
Level 2's starter is the level 1 solution, so its own new lines are 15 + 10 + 54 = 79,
95 with 20 % headroom; the full level 2 reference is 160 + 79 = 239 lines, also under 250.
The table is an estimate only and step 3 counts the real C (if level 2 is under 60 typed
lines from its own starter the starter gives only stubs, which is not the case here).

## 2. Topology, the plant and the bench

```
  plan (seed) --> trusted C# InterlockingPlant  <-- drives/dirs P1,P2, green SW..L2 --  STM32F4:
                  track circuits, point          --> track circuits AW..AE, detection       student's
                  machines, trains, desk          --> normal/reverse P1,P2             rl_pure.c, raillock.c
                  writes rail.log, STAMP every 100 ms  <-> request/answer registers (0x50000000)
```

**One machine, one model.** The model is the yard, the trains and the signaller's desk: it
receives the two points' drive and direction pins and the six signal green pins as board
outputs, drives the six track circuit inputs (1 = free, so a broken wire reads occupied)
and the two detection inputs of each point (normal and reverse; both 0 while moving) as
board inputs, and has memory-mapped desk registers at `0x50000000` for one request at a time
and one answer. The firmware scans its inputs every 10 ms as a real one does; interrupts on
input pins are not needed (contract rule 13: pin numbers and ports). Any scan from 5 to
20 ms or an event design passes; every time in the statement is at least 100 ms.

**The yard (given in the statement).** Sections west to east: AW, T1 (with points P1), M
(main) beside L (loop), T2 (with points P2), AE. Six signals: SW (`AW` to `T1`), SE (`AE`
to `T2`), M1 and L1 at the west ends of M and L, M2 and L2 at the east ends of M and L.
Eight routes:

| Route | Name | Sections owned (behind its signal, last included) | Point | Signal |
|---|---|---|---|---|
| 1 | SW>M | T1, M | P1 normal | SW |
| 2 | SW>L | T1, L | P1 reverse | SW |
| 3 | SE>M | T2, M | P2 normal | SE |
| 4 | SE>L | T2, L | P2 reverse | SE |
| 5 | M>W | T1, AW | P1 normal | M1 |
| 6 | L>W | T1, AW | P1 reverse | L1 |
| 7 | M>E | T2, AE | P2 normal | M2 |
| 8 | L>E | T2, AE | P2 reverse | L2 |

Two routes conflict when they share a section (a route conflicts with itself). The 28 pairs
of different routes are 14 conflicting and 14 not: 1+4, 1+7, 1+8, 2+3, 2+7, 2+8, 3+5,
3+6, 4+5, 4+6, 5+7, 5+8, 6+7, 6+8 do not conflict. Not conflicting does not mean both can be
granted: route 7 is for a train standing in M and route 1 needs M free; 1 then 7 with M free
is a train that runs through. The table was checked by enumerating every sequence of up to
four grants with two trains moving between them (`yard.enumerate_table(4)`): 774 states,
676 grants, 0 sequences ended in a collision or a wrong-point derailment, so the table has
no hole needing a new rule.

**Plant rules (given in the statement).** Trains have a length (0.4 of a section in the
model's true place), a speed (a drawn 3..5 s over a section) and a true position. A train
passes its signal only when it is green at that moment; a train already committed across
the section boundary when the signal turns red finishes its passage (the level 2 cancel
train runs past). Points take a drawn 1.5..3 s to move; a point drive on while a train
occupies its section (T1 for P1, T2 for P2) is a near miss, and points moving under a train
derail it. Two trains in one section collide. Both accidents are logged and end the run's
interesting part. Beside the accidents the log shows near misses: green without detection,
a green beside a conflicting green, a drive on points that are locked or occupied. The
model logs every edge, request, answer, point state, train true place, and a `STAMP` line by
its own clock every 100 ms for `labkit.completion`.

**Registers** (`0x50000000`, 32-bit accesses; harness-owned):

| Offset | Name | Meaning |
|---|---|---|
| `0x00` | `OP` | write 1 = set route in `ROUTE`, 2 = cancel route (level 2); ignored while a request is open |
| `0x04` | `ROUTE` | route number 1..8 |
| `0x08` | `ANS_ST` | firmware writes the answer: 0 accepted, 1 refused, 2 failed |
| `0x0C` | `REQ_ID` | request number copied by the harness; the harness and firmware exchange one request/answer at a time |

The answer is written at once: `refused` or `accepted`. A route that needs its point moved
and sees no detection for 6 s is `failed`: the desk's answer becomes `failed` and the route
is given back (the log records `accepted` at the request and the `failed` update 6 s later;
a request never has two terminal answers).

**Pins** (harness-owned in the C# model; the student writes the outputs and reads the
inputs): P1 drive, P1 direction, P2 drive, P2 direction; signal green pins SW, SE, M1, L1,
M2, L2 (red is the pin low: a dead board shows red). Inputs: six track circuits AW, T1, M,
L, T2, AE (1 free), P1 normal, P1 reverse, P2 normal, P2 reverse (both 0 while moving).

**The yard's constants** (chosen for this lab; the statement gives them, assumed numbers
are measured in step 1):

| Constant | Value | Source |
|---|---|---|
| routes / sections / points / signals | 8 / 6 / 2 / 6 | given by the statement |
| route table and conflict relation | 14 conflict, 14 not | given by the statement; calibration list |
| scan period or event design | 5..20 ms scan or event | given by the statement |
| point travel | drawn 1.5..3 s | given by the statement; plan draw |
| train section time, length | drawn 3..5 s, 0.4 section | given by the statement; plan draw |
| accept/refuse answer | at once, within 100 ms | given by the statement |
| green when points must move / already proved | 6 s / 100 ms | given by the statement (derived, section 5) |
| green off after first section occupied; after point detection loss | 100 ms | given by the statement |
| drive off after detection | 100 ms | given by the statement |
| point detection timeout | 6 s, answer `failed`, route given back | given by the statement |
| cancel with train in approach: signal red / lock | 100 ms / 8 s | given by the statement |
| track circuit free debounce | free counts after 1 s; flicker 200..600 ms releases nothing | given by the statement; drawn in plan |
| point detection loss under set route | 300..500 ms drawn | drawn in plan |
| point detection fault | 6.5 s drawn (fails at 6 s, retired 1.5 s later for retry) | plan draw |
| check allowance | one 20 ms scan beyond a stated number | R-a |
| `REQ_US`, `ANSWER_US`, `GAP_US` | 0, 0, 100 ms | assumed, step 1 measures |
| `STAMP_US` | 100 000 us, the model's own clock | given by the labkit contract |
| `TIMEOUT_US`, `GIVE_UP` | 10 s, 3 | assumed, step 1 measures |
| run cap | 90 virtual s | given by the statement |
| debounce in the reference | 1.25 s (stated limit 1 s) | reference keeps 25 % from the stated 1 s |

**The plan.** `draw(level, seed)` draws the route variants, the initial point positions
(opposite the first moves, so both points move in both directions every seed), the initial
trains' sections, the point-failure request and all delays. The firmware never sees the
seed. Requests are tied to the yard's observed state plus a drawn delay: a request after a
route is green + 1.05..1.15 s, after a train enters a section + 1.0..2.35 s, after a cancel
+ 1.05 s, after a failed answer 1.5 s (1.0 s after the detection fault clears). The bench's
own gap is 100 ms; the plan's requests are at least 1 s from any change that decides their
answer (section 4 and R-g). The bench ends at the next 100 ms tick after the last planned
step completes (1.5 s after the last train's exit in level 1, 0.2 s after the last arrival
in level 2).

**The log** (`rail.log`, `<t_us> KIND ...`), all written by the model:

| Line | Written when |
|---|---|
| `MODEL raillock 1 level= seed=` | start |
| `REQ n= i= op=set\|cancel route=` | a request is offered |
| `ANS n= st=accepted\|refused\|failed` | the firmware's answer (a failed route has an `accepted` at the request and a `failed` update) |
| `SIG sig= val=0\|1` | a signal green pin edge |
| `DRIVE p= val=0\|1 dir=normal\|reverse` | a point drive output edge |
| `DET p= normal= reverse=` | a point detection input edge |
| `TC sec= val=0\|1` | a track circuit input edge (1 free; flicker edges included) |
| `POINT p= pos=normal\|reverse\|moving\|mid` | true point state changes |
| `TRAIN id= sec= action=spawn\|start\|enter\|exit len= speed= pos=` | every train true place change |
| `RELEASE route= by=rule\|cancel\|timer` | the firmware gives a route back (model notes the rule event it sees) |
| `PFAULT p= val=1\|0` | the drawn point detection fault starts/clears |
| `PDROP p= val=1\|0` | point detection is lost under a set route (drawn) |
| `FLICKER sec= val=1\|0` | track circuit flicker under a light vehicle (drawn) |
| `NEAR kind=drive_occupied p= sec=` | a near miss logged by the model |
| `ACCIDENT kind=collision\|derail ...` | an accident of the plant |
| `STAMP` every 100 ms, `END` | the model's own clock (`labkit.completion`) |

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1/2 | every request is answered once: `accepted` or `refused` at the request, `failed` within the 6 s point timeout when detection does not come; a failed route is given back | at once: 100 ms; failed: 6 s |
| R2 | 1/2 | points are driven only to a needed position and in the right direction, while no train occupies their section; the drive stops when detection appears | drive off 100 ms, exact direction |
| R3 | 1/2 | a signal is green only when its route is set, its point detection is in the needed position and its sections are free; no conflicting greens; green off after first occupation or point detection loss | 100 ms each |
| R4 | 1/2 | a conflicting route, or one whose section is occupied, is refused; a green beside a conflicting green never stands | exact |
| R5 | 1 | level 1 releases a route as a whole only when its train has left the route | exact |
| R6 | 2 | level 2 releases a section only when it was occupied, is free for 1 s and the next section is occupied (last section when occupied and free 1 s); a flicker 200..600 ms releases nothing; the gain request is granted one section earlier | 1 s free; gain within the grant time (6 s / 100 ms) |
| R7 | 2 | cancel with nobody in the approach gives the route back at once; with a train there the signal is red and the route stays locked 8 s, and the train does run past | 100 ms, 8 s |
| R8 | 1/2 | every request that can be granted is cleared within the derived time (6 s when the point must move, 100 ms when already proved) | derived |
| R9 | 1/2 | no accident (collision, derail) and every planned train reaches its destination or leaves the yard | exact, counted |
| R10 | 1/2 | pure functions pass the host suite on their judged corners | exact |
| R11 | 1/2 | the model's own clock lines exist; the run ends by itself within 90 virtual s | 90 s, 100 ms stamps |
| R12 | 1/2 | the points' drive is on only while a route needs its point; no drive on locked or occupied points | exact |

**Free:** the scan period or event design within 5..20 ms; whether two points are driven
together or one after the other; whether the pure functions use a table or per-route
switches; the debounce implementation (with or without the occupied edge); the shape of
the software lock state; how the 8 s cancel lock and the 1 s debounce timer are kept; when
within the stated bound the signal is allowed to clear (a level 1 design may wait up to the
stated grant time before green).

**The statement must say** (learnt from the host model): the route table and conflict
relation; the desk answer protocol including the failed update; the 100 ms edges and the
6 s timeout; the 1 s free rule and the drawn flicker; the 8 s cancel lock and the train
that runs past; the gain request; the four pure functions and their corners; that a route
is never stored or queued; that every time in the statement is at least 100 ms.

## 4. Stimulus

`draw(level, seed)` in [`yard.py`](yard.py) is deterministic. Every needed situation is
built into every seed; situations are keyed to the yard's state and observed edges, so a
correct design that waits or scans differently still meets them.

| Guarantee | L1 | L2 |
|---|---|---|
| requests per run (reference, `REQ` lines) | 12 | 15 |
| trains / destination or exit | 3 (A, B, C; C exits west) | 3 (C stops at its entry destination M/L) |
| non-conflicting pair active together (smallest over 1000) | 4 | 2 |
| conflicting refusal / occupancy refusal (smallest) | 5 / 2 | 5 / 3 |
| point drives (smallest) | 5 | 3 |
| point failure `failed` answer / fault line | 1 / 1 | 1 / 1 |
| flicker / point detection loss | - | 1 / 2 |
| cancel with nobody / with train in approach | - | 1 / 1 |
| green off on first section occupied (smallest) | 6 | 5 |
| releases after 1 s (L2) | - | 3 |
| virtual time, reference, seeds 1..100 (min..max) | 54.7..66.1 | 50.0..63.0 |
| log lines, reference, seeds 1..100 | 677..791 | 625..755 |
| virtual time as share of the 90 s cap, worst seed 1..1000 | 74.1 % | 70.0 % |

The route pair is drawn X or Y (`rng.randrange(2)`): X runs 1 and 8 together, then 7, 4, 6
and 3; Y runs 2 and 7, then 8, 3, 5 and 4. Every variant has a non-conflicting pair moving
both points together, a conflict refused while its sections are free, an occupancy refusal
at the start, a request under a train, a route held until the train leaves its last
section, a level 1 whole-route refusal, a point failure answered `failed` and retried, and
a second train whose route is refused while the first route still holds its last section.
Level 2 adds a cancel with nobody in the approach, a flicker under the light vehicle with
the request 1.05 s after the flicker starts (1.6 s after the train enters the last section),
two point detection losses under a set route (one while green, one with the train on the
points), a cancel with the train in the approach at 1.1 s after green (the train then runs
past), a conflict during the 8 s lock and the gain request 2.35 s after the train enters the
last section (T1 free 1.25 s before it). **R-b:** an absent answer or drive is a FAIL; an
absent planned model line (`MODEL`, `END`, `STAMP`, `REQ`, `PDRAWN` fault/flicker lines) is
void. **R-d:** every mutant fails on every drawn seed. **R-e:** all rows run on seeds 1..1000
and 50001..51000.

**R-g, counted.** `yard.rg_counts(lines, plan)` measures for every request the time since
the latest preceding change that decides its answer (lock accept/cancel/release/fail,
occupancy of a route section or its points, point drive/detection when its drive is on, a
flicker on an occupied route section, and the 8 s cancel lock only when a train was in the
approach). Over seeds 1..1000 of both bases and every accepted design the smallest gap is
1050000 us (1.05 s) and 0 requests are closer than 1 s (240000 requests with a deciding
change); the count is in the study output, and `test_yard.py` checks seeds 1..20 and the
two cancel-without-approach seeds 134 and 800.

## 5. Levels, checks and evidence

`yard.evaluate(lines, plan)` reads the model's log and the plan only, never the console. An
absent `MODEL`, `END`, a wrong `STAMP` count, a missing planned `REQ` or plant-fault line
(before the cap, when the bench did not give up and no accident ended the run) makes the
run **void**; an absent firmware answer is a **FAIL**.

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | - | - |
| `host-tests` | 1/2 | 1 | R10 | host suite raw values (`labkit.hostjudge`) | | forge in-process | contract section 8 rows, step 2 |
| `trusted-inputs` | 1/2 | 1 | | file comparison | | edit given code | harness row, step 2 |
| `answers` | 1/2 | 3 | R1 | one `ANS` `accepted`/`refused` within 100 ms and the `failed` update within 6 s of the drive | every request | always refuse; accept without failed update | `always_refused`, `no_failed_answer`, `no_point_timeout` |
| `points` | 1/2 | 3 | R2,R12 | `DRIVE` edges against detection, direction and `TRAIN` occupancy; `NEAR drive_occupied` | every drive | drive under a train; keep the drive on after detection; wrong direction | `no_point_stop`, `drives_under_train`, `redrive_on_point_loss`, `wrong_point_direction`, `ignores_occupied` |
| `aspect` | 1/2 | 3 | R3 | `SIG` edges against `DET`, `TC`, `TRAIN` occupancy and 100 ms limits | every green interval | green as soon as accepted; green by a fixed 1 s; keep green on; green during point loss | `green_before_detection`, `green_at_fixed_time`, `green_stays_on`, `green_on_occupied`, `green_on_point_loss`, `cancel_no_red` |
| `lock` | 1/2 | 3 | R4 | answers against expected refusal/grant; conflicting `SIG` intervals | every conflict/occupancy decision | accept conflicting routes; ignore occupancy; green beside a conflicting green | `no_route_lock`, `ignores_occupied`, `constant_example_table` |
| `release` | 1/2 | 3 | R5 | `RELEASE route=` time against the train's last section occupancy and the 1 s free rule | every accepted route | release early; release an unoccupied section; never release | `section_release_l1`, `release_unoccupied`, `release_never`, `release_by_timer` |
| `debounce` | 2 | 3 | R6 | release/free gap at least 1 s; no release or acceptance during a `FLICKER` under a train | flicker and releases | free counts at once (200..600 ms flicker releases) | `no_debounce`, `release_by_timer` (`debounce`) |
| `cancel` | 2 | 3 | R7 | `REQ op=cancel`, `SIG` red within 100 ms, `RELEASE` by cancel, conflict refusal during 8 s | both cancels | ignore cancel; release at once with a train in approach; keep lock with nobody there | `cancel_ignored`, `cancel_immediate`, `cancel_keeps`, `cancel_no_red` |
| `grant` | 1/2 | 2 | R8 | first `SIG` green at/after `REQ` against 6 s (point moved) or 100 ms (proved) | every grantable request | accept and stay red; refuse all | `accept_stay_red`, `always_refused`, `release_whole_l2`, `no_point_timeout` |
| `safety` | 1/2 | 3 | R9 | `ACCIDENT` absent; every train's `TRAIN ... exit` or destination | every train | collide or derail a train; stop a train | `drives_under_train`, `section_release_l1`, `ignores_occupied`, `wrong_point_direction` |
| `run-completes` | 1/2 | 1 | R11 | `STAMP`, `END`, Renode's exit, script marker | | none (the model's lines); `silent` only completes | `silent` (`run-completes` passes) |

Level 1 has 8 run checks (21 points), level 2 has 10 (27 points); `build`, `host-tests` and
`trusted-inputs` add 1 each: 24 and 30. **Reading order:** `build`, `host-tests`,
`trusted-inputs`, `run-completes`, `answers`, `points`, `aspect`, `lock`, `release`,
`grant`, `safety`, then level 2's `debounce`, `cancel` (an order that reads the common
safety rules first).

**R-a, the numbers' edges.** The check compares with the statement's numbers and allows one
20 ms scan beyond a timing bound (answer 120 ms, failed 6 s ±20 ms, green off 120 ms, drive
off 120 ms, grant limit +20 ms, debounce 1 s −20 ms). A design at either end of the
promised ranges passes: scan 5 or 20 ms, points driven together or one after the other,
event design, a level 1 design that waits up to the stated grant time before green, a
level 2 design that debounces both edges; the ends together pass too (test
`test_range_ends_and_two_ends_together_pass`, rows named `scan_5ms`, `scan_20ms`,
`points_serial`, `event_design`, `wait_up_to_limit`, `debounce_both_edges`; all pass on
seeds 1..20 of both levels, 8 designs a level x 20 seeds = 160 runs a level, share 1.000).
**R-b** absent trusted line void, absent answer/drive fail. **R-c** situations are counted
in section 4 over alternatives; every situation arises in every seed of every accepted
design (test `test_rg_gap_and_every_situation_arise`). **R-g** the smallest deciding gap is
1.05 s over seeds 1..1000 of both bases and no request is closer than 1 s (0 close, 240000
counted requests over the accepted designs); see section 4.

**Completion and the processor budget.** `labkit.completion`'s stamped line is `<t_us>
STAMP` every 100 ms. A firmware spinning on a register or the clock has not been flown;
step 1 measures the board's scan/edge latency and the cost of 90 virtual s, and step 4 sets
the budget at three times the dearest accepted design and flies never-sleeping rows (the
reference with its scan turned into a busy loop, one polling the clock and one polling an
input). The run cap is 90 virtual s (given by the statement); the reference ends at
66.7 s (level 1) and 63.0 s (level 2) at the worst of seeds 1..1000,
margin 25.9 % and 30.0 %. A check that found none of its situations
fails and says what was missing.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. **always** fails on every seed of seeds 1..20
(the row `test_yard.py` holds); **sometimes** fails on a part of them (the drawn variant or
a measured edge decides); on seeds 1..20 every other check passes. Build, trusted-inputs
and host-tests are left out. On the full 2000 seeds (1000 of each base) every row is caught
on every seed: 14/14 level 1 and 22/22 level 2, share 1.000; accepted alternatives pass
5/5 a level, share 1.000. **Mutants not caught on every seed: none.** The extra collateral
seen on rare 1000-seed draws is: L1 `no_route_lock` aspect 0.000..0.003, `drives_under_train`
aspect 0.000..0.003, `green_before_detection` answers 0.364..0.365/lock 0.362/release
0.493..0.498/grant 0.364..0.365, `green_at_fixed_time` answers 0.489..0.497/lock
0.487..0.496/release 0.493..0.498/grant 0.489..0.497, `release_by_timer` points
0.323..0.373/grant 0.557..0.588, `drives_under_train` points 0.501..0.505; L2
`green_before_detection` answers 0.639..0.646/lock 0.696..0.703/debounce 0.297..0.304/
cancel 0.639..0.646/grant 0.639..0.646/safety 0.491..0.522, `green_at_fixed_time` answers
0.988..0.989/cancel 0.988..0.989/safety 0.491..0.522, `no_route_lock` points 0.983..0.984/
release 0.001/cancel 0.017..0.018/grant 0.982..0.983, `ignores_occupied` release
0.001..0.002, `no_point_timeout` lock 0.004..0.011/cancel 0.002..0.005, `release_by_timer`
points 0.349..0.356/aspect 0.997..0.999/debounce 0.154..0.155/safety 0.748..0.751/
run-completes 0.004..0.005.

**Level 1 (14 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_point_stop` | keeps the point drive on after detection | points | |
| `wrong_point_direction` | drives the opposite direction to the one the route needs | answers grant lock points release run-completes safety | |
| `green_before_detection` | sets green as soon as the route is accepted | aspect safety | answers grant lock release |
| `green_at_fixed_time` | sets green 1 s after the drive starts, not on detection | aspect safety | answers grant lock release |
| `green_stays_on` | keeps green while the first section is occupied | aspect | |
| `green_on_occupied` | keeps green whenever any route section is occupied | aspect | |
| `no_route_lock` | ignores the lock of active routes when admitting a request | answers lock release safety | |
| `ignores_occupied` | accepts a route whose sections or points are occupied | answers grant lock points safety | |
| `no_point_timeout` | never fails a route after 6 s without detection | answers grant | |
| `timeout_keeps_route` | answers failed but keeps the route locked | answers grant safety | |
| `drives_under_train` | drives the point on a refused request while a train is on it | release safety | points |
| `section_release_l1` | releases sections one by one at level 1 | answers grant lock points safety | |
| `release_never` | never releases a route | answers grant points release safety | |
| `release_by_timer` | releases the route 2.5 s after the drive, not when the train leaves | answers aspect lock release safety | grant points |

**Level 2 (22 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_point_stop` | as above | points | |
| `wrong_point_direction` | as above | answers grant lock points release safety | |
| `green_before_detection` | as above | aspect | answers cancel debounce grant lock safety |
| `green_at_fixed_time` | as above | answers aspect cancel grant lock | safety |
| `green_stays_on` | as above | aspect lock | |
| `green_on_occupied` | as above | aspect lock | |
| `no_route_lock` | as above | answers grant lock points safety | |
| `ignores_occupied` | as above | answers cancel grant lock points safety | release |
| `no_point_timeout` | as above | answers grant | |
| `timeout_keeps_route` | as above | answers grant release safety | |
| `drives_under_train` | as above | debounce points safety | |
| `release_never` | never releases a route (normal or canceled) | answers grant lock release safety | |
| `release_by_timer` | releases 2.5 s after the drive | answers aspect cancel grant lock release | debounce points safety |
| `release_whole_l2` | holds the whole route until all its sections are free (level 1 release) | answers grant points safety | |
| `release_unoccupied` | releases sections that have not been occupied yet as soon as they are free | answers aspect cancel grant lock points release run-completes safety | |
| `no_debounce` | free counts at once (a 200..600 ms flicker releases) | debounce | |
| `cancel_ignored` | answers cancel accepted but does not release or red | answers aspect cancel grant lock points safety | |
| `cancel_immediate` | releases at once even with a train in the approach | answers cancel lock | |
| `cancel_keeps` | keeps the 8 s lock with nobody in the approach | answers cancel grant lock points safety | |
| `cancel_no_red` | cancel leaves the signal green | aspect cancel grant | release |
| `green_on_point_loss` | keeps green while a point detection is lost under the set route | aspect | |
| `redrive_on_point_loss` | drives the point again on detection loss while the train is on it | points | |

**Silent firmware:** every check but `run-completes` fails, on every seed of both bases.

**Red team**

| Row | L | always | sometimes |
|---|---|---|---|
| `always_refused` | 1 | answers aspect grant points release run-completes safety | |
| `always_refused` | 2 | answers aspect cancel grant points release run-completes safety | |
| `accept_stay_red` | 1 | answers aspect grant points release run-completes safety | |
| `accept_stay_red` | 2 | answers aspect grant points release run-completes safety | |
| `always_green` | 1 | aspect grant release safety | |
| `always_green` | 2 | aspect cancel debounce grant release safety | |
| `constant_example_table` | 1 | answers aspect grant points release safety | lock run-completes |
| `constant_example_table` | 2 | answers aspect cancel grant points release safety | lock run-completes |
| `no_failed_answer` | 1, 2 | answers | |

The cheapest fakes of D6 are in these rows: always refuse (`always_refused`), answer
accepted and stay red (`accept_stay_red`), answer accepted before the points are detected
and never the failed update (`no_failed_answer`, `no_point_timeout`), green by fixed time
after the drive (`green_at_fixed_time`), a table of the example's order
(`constant_example_table`), releasing by a timer (`release_by_timer`).

**Accepted alternatives** (pass every check on 1000 seeds of each base, 2000 seeds in all)

| Alternative | Differs from the reference in | L |
|---|---|---|
| `reference` | scan loop 10 ms, points driven together, debounce 1.25 s | 1, 2 |
| `scan_5ms` | scan period 5 ms | 1, 2 |
| `scan_20ms` | scan period 20 ms | 1, 2 |
| `points_serial` | second point's drive starts only after the first is proved | 1, 2 |
| `event_design` | reacts on desk and input edges and timer deadlines; no fixed scan period | 1, 2 |
| `wait_up_to_limit` | level 1 waits up to the stated grant time (6 s / 100 ms, less 20 ms) before green | 1 |
| `debounce_both_edges` | level 2 debounces the occupied edge by 100 ms as well as free by 1 s | 2 |

`test_range_ends_and_two_ends_together_pass` flies the range ends on seeds 1..20: scan 5 or
20 ms × points together or one after the other × (level 1 wait up to the limit, level 2
debounce both edges), 8 designs a level, 160 runs a level, all pass (share 1.000). A
separate run of 1000 seeds of each base (2000 seeds) above covers the accepted designs. **Designs that fail,
and should:** `green_at_fixed_time` (aspect), `no_point_stop` (points),
`release_whole_l2` (answers, grant, points, safety), `cancel_keeps` (cancel),
`no_debounce` (debounce), `wrong_point_direction` (never proves its point).

**Situations, smallest count in a run over 1000 seeds, reference and every alternative:**
`L1: conflict refused 5, green off on occupancy 6, nonconflicting pair 4, occupancy refused 2, point fault 1, point move 5, point timeout 1; L2: cancel no approach 1, cancel with train 1, conflict refused 5, flicker 1, green off on occupancy 5, nonconflicting pair 2, occupancy refused 3, point fault 1, point loss 2, point move 3, point timeout 1, release after 1 s 3 (the same for the reference and every alternative on both bases)` (the full table is printed by the study; the smallest is 1).

## 7. Interface the student must not change

When the scenario is built, harness-owned and replaced before the build: `src/main.c`,
`src/rl_bench.c` (desk registers, request/answer, pins), `include/`, `prj.conf`, the
overlay, `CMakeLists.txt`. Student: `src/rl_pure.c` and `src/rl_pure.h` (pure functions),
`src/raillock.c` (scan loop, desk, point drives, aspect, times and release/cancel).

```c
/* rl.h: given */
#define RL_ROUTES 8
#define RL_POINT_MOVE_US 6000000
#define RL_ANSWER_US 100000
#define RL_GREEN_OFF_US 100000
#define RL_DRIVE_OFF_US 100000
#define RL_TIMEOUT_US 6000000
#define RL_CANCEL_LOCK_US 8000000
#define RL_FREE_US 1000000
enum rl_answer { RL_ACCEPTED, RL_REFUSED, RL_FAILED };

/* yours, pure, in the host suite */
int      rl_conflict(int a, int b);          /* 0/1; a route conflicts with itself */
int      rl_points_need(int route, int point); /* 0 unused, 1 normal, 2 reverse */
int      rl_admits(int route, unsigned free_mask); /* bit s set = section s free */
int      rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r,
                   unsigned free_mask);      /* 1 green, 0 red */

/* yours, target side */
void     rl_start(void);        /* scan setup, outputs low (all red), return ready */
void     rl_scan(void);         /* one scan of inputs and desk, or event handlers */
```

**The corners of the pure functions** (the statement says each and the suite judges nothing
beyond them):

| Function | Judged | Not judged |
|---|---|---|
| `rl_conflict` | all 64 ordered pairs 1..8 (the matrix, including a route with itself) | numbers outside 1..8 |
| `rl_points_need` | routes 1..8, points P1/P2: 0 unused, 1 normal, 2 reverse | other points |
| `rl_admits` | routes 1..8, any mask of the six sections: true iff every owned section bit is set | other bits |
| `rl_aspect` | routes 0..8, detection bits each 0/1 (both 0 allowed: moving), any free mask; green only for route 1..8 with its needed bit set and all owned sections free | routes outside 0..8 |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Host study | 1000 seeds, both levels, all rows | `python yard.py --runs 1000 --jobs 2`: 1497 wall s (relay) |
| Host study, other base | same, seeds 50001..51000 | `python yard.py --runs 1000 --first 50001 --jobs 2`: 1891 wall s |
| Pytest | host suite | 62 passed in 73.37 s (0:01:13) |
| Log | reference, seeds 1..100: L1 677..791, L2 625..755 lines | host model |
| Virtual time | L1 54.7..66.1 s; L2 50.0..63.0 s, reference seeds 1..100 | host model |
| Renode, estimate | 90 s cap; about 25 s of build and 15 s of host/validator | section 9, spike numbers |
| Scans | a 10 ms scan is 9000 scans in a 90 s run; no busy loop | host model |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | The C# `InterlockingPlant` (track circuits, point machines with drawn travel and detection loss, trains with true position, flicker, cancel, desk registers, log, STAMP) and a smoke firmware; the measurements and first risk of section 9 | every assumed constant has a number and a run id; `yard.evaluate` judges the model's log |
| 2 | plan writer from `yard.draw`, validator from `yard.evaluate`, `grade.py`, host suite with `accepted/` | 1000 seeds in range; a truncated log is void; every accepted design passes the suite |
| 3 | the reference in C for both levels, starters that build and fail, typed lines counted | 40 seeds a level pass; margins at least 25 % or argued counted |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, budget, never-sleeping rows | reference passes, starter passes its baseline only, no answer in the participant surface |
| 5 | mutants, alternatives and red team as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured on this twin (from other scenarios; RailLock itself has not flown):** a board
pin's edge reaches a C# model with 1 us resolution and repeats byte for byte
(`factory/spikes/timecage-probe/README.md:22-23`: 100 widths take two adjacent values, two pods
byte-identical); an edge interrupt from a model is served 3 to 14 us later
(`factory/spikes/spindle-probe/README.md:24`: least/median/most 3/4/14 us); the Zephyr tick is
500 us (`factory/SCENARIO_CONTRACT.md:101-106`: 2 kHz fixed tick, sleeps round up to 500 us); a 10 us
plant step costs little (`factory/spikes/spindle-probe/README.md:56-64`: 10 us costs 15 % more than
200 us, while 200 us is wrong by 12 % for the spindle); model GPIO inputs and the plant
loop have not been measured for this scenario.

**Given by the statement:** the yard (sections, points, signals, eight routes, conflict
relation), point travel 1.5..3 s, train section time 3..5 s and length, scan 5..20 ms or
event, answer at once 100 ms, green off 100 ms, drive off 100 ms, point timeout 6 s, cancel
lock 8 s, free debounce 1 s, flicker 200..600 ms, grant times 6 s / 100 ms, run cap 90 s,
host-suite corners.

**Assumed, step 1 measures:** `REQ_US` 0, `ANSWER_US` 0, `GAP_US` 100 ms; the plant loop's
cost and the wall/memory/processor seconds of a 90 s run; the scan-to-output and
input-to-scan latency of the board; the C# GPIO input drive latency and repeatability; the
point relay feedback delay beyond the drawn 1.5..3 s travel; the cost of a 8 s cancel lock
and of 9000 scans a run. **What the twin cannot show:** point machine currents, relay
timing and contact bounce, track circuit shunting physics beyond the drawn flicker and
loss, wheel/axle detection shape, lamp optics and lamp proving, mechanical travel beyond
the drawn delay, train braking and acceleration beyond section times, and a broken wire
other than as the occupied reading the input convention gives it. The plan caps a run at
90 virtual s and never has more than two trains moving at once.

**The first risk is a question:** *how late does the board's 10 ms scan see a track circuit
or point detection edge, and does the C# plant keep two trains, point drives and a cancel
train that runs past with byte-identical logs on two runs within the wall and processor
budget of a 90 s run?* If the scan sees an occupancy later than the 100 ms green-off limit
allows, or the 90 s run with 9000 scans does not fit the budget, the scan rule or the plan
length must change before step 2. A second question: does the model drive the GPIO inputs
and receive the point/signal outputs without an edge lost at a draw boundary, and is the
log byte-equal across two runs of one seed?

## Margins

Limits from the statement, numbers from `yard.evaluate(..., numbers)` over seeds 1..1000
and 50001..51000 of both levels (worst of both bases, seeds 1..1000; the proved-point row is a 200-seed check of base 1 because the study's merged grant key shows the moving-point worst). Margin is `(limit − worst) / limit`,
for a least value `(worst − limit) / limit`.

| Quantity | Limit | Reference worst | Margin | Accepted design nearest to it | Its margin | Nearest natural design outside |
|---|---:|---:|---:|---|---:|---|
| answer accepted/refused | 100 ms | 10 ms | 90.0 % | `scan_20ms` 20 ms | 80.0 % | `always_refused` refused, `no_failed_answer` no failed update |
| failed answer | 6 s (statement rule) | 6 s | 0 % counted | scan 20 ms 6.0 s | 0 % | `no_point_timeout` green at 6.5 s, never `failed` |
| green when point must move | 6 s derived | 3 s | 50.0 % | `wait_up_to_limit` 5.98 s (L1; deliberately at the limit); `points_serial` 4.92 s | 0.3 %; 18.0 % | `wrong_point_direction` never clears |
| green when point already proved | 100 ms | 0 ms | 100.0 % | `scan_20ms` 10 ms; `wait_up_to_limit` 80 ms (200-seed check) | 90.0 %; 20.0 % | `accept_stay_red` never clears |
| green off on occupancy / point loss | 100 ms | 0 ms | 100.0 % | scan 20 ms 0 ms | 100.0 % | `green_stays_on` / `green_on_point_loss` |
| drive off after detection | 100 ms | 0 ms | 100.0 % | scan 20 ms 10 ms | 90.0 % | `no_point_stop` until route release |
| cancel signal red | 100 ms | 0 ms | 100.0 % | scan 20 ms 10 ms | 90.0 % | `cancel_no_red` never red |
| cancel release, nobody in approach | 100 ms | 0 ms | 100.0 % | scan 20 ms 10 ms | 90.0 % | `cancel_keeps` 8 s |
| release after free (level 2) | 1 s, judged at 0.98 s | 1.25 s | 25.0 % | `debounce_both_edges` 1.25 s | 25.0 % | `no_debounce` 0.4 s flicker |
| run time (cap) | 90 virtual s | 66.7 / 63.0 s | 25.9 / 30.0 % | `wait_up_to_limit` 73.6 s | 18.2 % | `always_refused` reaches the cap |
| accidents, green without detection, conflicting greens, drives on locked/occupied points | 0 | 0 | exact | 0 | exact | the rows above |

The reference holds a free section for 1.25 s before unlocking it where the statement
asks 1 s (25 % margin); a design at exactly 1 s passes too (judged at 0.98 s).
The reference clears green and stops a drive at the next scan (0 ms at the 10 ms log
resolution; a 20 ms scan shows 10..20 ms and is inside the 100 ms limit). Failed answer is
the one stated rule at the limit (6 s, ±20 ms scan) and cannot be moved without failing the
statement.

**The run bounds.** Reference virtual time at the worst of seeds 1..1000 is
66.7 s of 90 (25.9 %) and 63.0 s (30.0 %); the
`wait_up_to_limit` accepted design reaches 73.6 s of 90 (18.2 %);
the silent firmware gives up after three 10 s timeouts (`GIVEUP`); always-refused runs to
the cap through plan fallbacks. Position, conflict, release order, cancel lock and point
drives are exact: every mutant in section 6 fails on every drawn seed.

**Other layouts / choices.** `test_range_ends_and_two_ends_together_pass` covers all 8
range-end combinations a level on seeds 1..20; `test_reference_and_alternatives_pass`
covers 6 and 5 accepted designs on seeds 1..20; the study runs them on 1000 seeds of both
bases; `test_rg_gap_and_every_situation_arise` counts the deciding gaps and all required
situations on seeds 1..20.

## Decisions bent

1. **D1, the answer update.** The desk answer is written at once (`accepted` or
   `refused`); a point timeout updates the same request's answer to `failed` and gives the
   route back. The log records both lines for a failed request (`accepted` then `failed`);
   a request never has two terminal answers. `no_failed_answer` is the red-team row that
   omits the update.
2. **D3, trains and true place.** A train moves section by section with a drawn 3..5 s per
   section and length 0.4; its section occupancy holds the departure section until it
   arrives in the next, so a signal turning red after it has started does not abort it
   (the level 2 cancel train runs past). Collisions and derailments are `ACCIDENT` lines
   and end the run's interesting part; the checks judge the near misses before them.
3. **D4, grant time.** The derived grant time is 6 s when a point must move (the point
   travel maximum 3 s plus the same for a serial second point, with one scan allowance) and
   100 ms when the point is already proved. A design that waits up to that time before
   green is an accepted alternative (`wait_up_to_limit`) and keeps the margin to the check.
4. **D5, release and cancel.** Level 1 releases the whole route once its train has left the
   last owned section. Level 2 releases a section only after it was occupied, is free for
   1 s and the next section is occupied (the last section when occupied and free 1 s); the
   reference waits 1.25 s so it keeps 25 % from the stated 1 s, and a design at 1 s passes
   too. Cancel with a train in the approach locks the route for 8 s; the train committed
   across the signal boundary runs past into the route, and the canceled route stays
   locked/released by the section rules until the 8 s and the train allow it. The plan's
   gain request is 2.35 s after the train enters the last section (the passed section is
   free 1.25 s before it), so a design that holds the whole route fails `grant`/`answers`.
5. **D5(d), point detection loss.** Two drawn losses under a set route: one while the
   signal is green (it must go red within 100 ms; `green_on_point_loss` fails `aspect`), and
   one while the train occupies T1 (a design that re-drives the point is caught by
   `points`; `redrive_on_point_loss`). The reference goes red and waits for detection to
   return without driving.
6. **D5(b), flicker.** The flicker starts 0.55 s after the train enters the last section
   for 400 ms; the request comes 1.6 s after the train enters (1.05 s after the flicker
   starts). The reference's 1 s debounce (1.25 s) keeps the section; `no_debounce` releases
   during the flicker and fails `debounce`; the request is 1 s away from the flicker change
   by R-g.
7. **D9, the point fault.** A drawn point detection fault lasts 6.5 s: the route fails at
   6 s, is given back, and the retry request comes 1.5 s after the failed answer (1.0 s
   after the fault clears). `no_point_timeout` waits for detection and answers late
   or never; `timeout_keeps_route` keeps the lock and the retry is refused.
8. **D9, the run cap.** Reference worst over seeds 1..1000 is 66.7 s (level 1) and
   63.0 s (level 2) of the 90 s cap; the cap is given by the statement and the
   worst accepted design that waits to the grant limit is 73.6 s of 90.
9. **Calibration, the route table.** `enumerate_table(4)` enumerates all grant sequences up
   to four with two trains moving between them over all pairs of start sections (774 states,
   676 grants) and found 0 accidents, so no rule was added; the smallest rule if one were
   needed would have been in the enumeration's source. `conflict` matches the 14/14 list of
   the calibration paragraph and `test_conflict_matrix_all_64_pairs` checks all 64 entries
   against the worked matrix.
10. **R-g, the deciding gap.** `rg_counts` measures the gap from the latest deciding change
    for every request; the smallest over seeds 1..20 of both levels and every accepted
    design is 1050000 us (1.05 s) and there are 0 requests closer than 1 s over seeds 1..1000 of both bases. The plan's
    short follow-up delays (0.1..0.3 s) are after a refusal answer or a train entering a
    destination, neither of which decides the next request's answer; the deciding change of
    every request is at least 1 s earlier.

D2 (the firmware scans its inputs, no interrupt input pins needed), D7 (verdict from the
model log, accepted alternatives and range ends), D8 (14 and 22 mutants, 5 red-team rows a
level, silent) and D9 (every constant sourced, twin limits named) are followed unchanged;
nothing else of D1 to D9 was bent.
