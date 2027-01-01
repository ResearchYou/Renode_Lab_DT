# RailLock: a passing-loop interlocking that holds what must not be released (design spec)

Branch `dev/raillock-spec`; scenario branch when built `stm32f4/raillock` (RailLock is a
working name); candidate C11 of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec.
One STM32F4 (`stm32f4_disco`, Zephyr 4.4.1), one trusted C# model (written in build step 1)
that is the yard, the trains and the signaller's desk. Host model [`yard.py`](yard.py), tests
[`test_yard.py`](test_yard.py) (75 tests). Numbers are from `python yard.py --runs 1000 --jobs 3`,
seeds 1..1000, and the same with `--first 50001`, seeds 50001..51000: 2000 seeds a level. The yard in C#
has flown (build step 1, branch `stm32f4/raillock`) with a smoke firmware that ports the reference policy and ten wrong
rows; the verdicts there are the host model's. The host suite, the
grader, the references and the starters are written and flown (steps 2 and 3, same branch); images, rows in C and statements are not.

## 1. Story, goals, what the student writes

**This statement is the standard.** Every level's statement carries its rules in full: the
yard's six sections, two points, six signals and eight routes, the route table and the
conflict rule, the inputs and outputs, the desk registers, accept/refuse at once, point
drive and its 6 s timeout, the aspect rule and its 1 s / 7 s green limits, the 100 ms signal
and drive limits, the panel register, the release rule and cancel of that level, the trains
with length and braking point, and the host suite's corners. None says "as in level 1".

A single line crosses a passing loop at a small station. A signaller's desk asks for one of
eight routes; the interlocking locks the route, drives and proves the points, clears the
signal only when every point and track circuit is proved, and unlocks each section only
when it may safely be given back. The hard part is not the green lamp: it is what must NOT
be released yet while a train still stands in a section, while a light vehicle makes a track
circuit flicker free, while a train in the approach cannot stop, or while a point machine
has lost correspondence. The firmware sits behind a board: it sees pins, track circuits,
point detection and the desk, writes drives, signal pins, answers and one panel register.

Learning goals:
1. the route table and the conflict relation: eight routes, six sections, two points, 14 of
   the 28 different pairs conflicting, and the difference between "not conflicting" and
   "both can be granted now";
2. the pure functions: `conflict`, `points_need`, `admits`, `aspect`, judged by a host
   suite at their stated corners;
3. accept or refuse at once, drive the points, stop the drive on detection, fail a route
   that sees no detection for 6 s and give it back;
4. an aspect that is green only when the route is set, its point is detected in the needed
   position and its sections are free, goes red within 100 ms of the first section being
   occupied, a point losing detection or a cancel, and clears within 1 s of proof and 7 s of a
   request that does not fail;
5. level 1: a route is released as a whole only when its train has left it, and the panel
   register `LOCKS` holds one bit per section while a route owns it;
6. level 2: release section by section behind the train when it was occupied, is free again for
   1 s without a break and the next section is occupied (or it is the last). A light vehicle's
   circuit can read free for up to 2 s while its front has not reached the next section, and
   never longer than 600 ms once it has: that is why both conditions stand in the rule. Cancel
   at once with nobody in the approach and with the signal red at once plus an 8 s lock (8.0..8.5 s) with a train there
   (the train does run past); no drive on points that are locked or occupied; grant a request
   one section earlier than the whole route being free when the passed section permits it;
   remember that a route stays red once its train has passed the signal.

**How it differs from PressGuard and UndaVerde, its nearest scenarios.** PressGuard grades
two channels and telegrams of a press with a safety relay: the firmware's state is its own
sensors and its messages. UndaVerde grades phases that follow the clock and a corridor
synchronisation: the state that decides a phase is time and the neighbouring controller's
lamp. RailLock's state is other things' state — track circuits, point correspondence and
train positions — and its hard part is a release rule: a section may be unlocked only after
the right occupation order, a track circuit that flickers under a light vehicle may not
release, and a route cancelled under an approaching train stays locked for 8 s because the
train may still run past the red signal. It adds point machines (drive, direction and
correspondence, 6 s timeout), eight routes and the conflict table, a green aspect whose only
proof is detection and free sections, a panel of white section lights (`LOCKS`), and trains
with length whose rear leaves a section after the front has entered the next one.

**Typed lines** (estimate: non-blank C lines of each part, sketched from the host model's
pure functions and its reference policy, plus 20 %; step 3 counts the real reference):

| Part | L1 (from the starter) | L2 adds |
|---|---:|---:|
| pure: `conflict` 10, `points_need` 8, `admits` 6, `aspect` 14 | 38 | - |
| scan loop, input read, desk request/answer, accept/refuse, LOCKS write | 56 | 18 (cancel) |
| point drive, stop on detection, 6 s timeout, aspect and green limits, 100 ms edges | 46 | 12 |
| route lock, whole-route release, liveness | 32 | - |
| section-by-section release 18, 1 s free debounce 12, cancel 8 s lock 12, point loss 12, passed memory 4 | - | 62 |
| sum / +20 % | 172 / **206** | 92 / **110** (full solution 264) |

Level 1 is 38 + 56 + 46 + 32 = 172 typed lines, 206 with 20 % headroom, against 250.
Level 2's starter is the level 1 solution, so its own new lines are 18 + 12 + 62 = 92,
110 with 20 % headroom; the full level 2 reference is 172 + 92 = 264 lines, so the
section-by-section release and cancel parts must be kept tight (the host reference's own
logic is about 215 typed non-blank Python lines; the estimate names the risk). The table is
an estimate only and step 3 counts the real C.

## 2. Topology, the plant and the bench

```
  plan (seed) --> trusted C# InterlockingPlant  <-- drives/dirs P1,P2, green SW..L2, LOCKS --  STM32F4:
                  track circuits, point          --> track circuits AW..AE, detection           student's
                  machines, trains, desk          --> normal/reverse P1,P2                      rl_pure.c, raillock.c
                  writes rail.log, STAMP every 100 ms  <-> request/answer/LOCKS registers (0x50000000)
```

**One machine, one model.** The model is the yard, the trains and the signaller's desk: it
receives the two points' drive and direction pins, the six signal green pins and the panel
register `LOCKS` as board outputs, drives the six track circuit inputs (1 = free, so a broken
wire reads occupied) and the two detection inputs of each point (normal and reverse; both 0
while moving) as board inputs, and has memory-mapped desk registers at `0x50000000` for one
request at a time, one answer and the panel. The firmware scans its inputs every 10 ms as a
real one does; interrupts on input pins are not needed (contract rule 13: pin numbers and
ports). How often the firmware looks is free (any scan period at any phase, or an event
design): every time in the statement is at least 100 ms, and every limit holds. In the host
model the firmware gets one `Board` object with `now`, `tc(sec)`,
`det(point)`, the open `request` (number, op, route), and the writes `drive(point, on, dir)`,
`green(signal, on)`, `answer(number, st)` and `locks(mask)`; it has no plan, plant or sim
attribute (test `test_fw_sees_only_the_board`).

**The yard (given in the statement).** Sections west to east: AW, T1 (with points P1), M
(main) beside L (loop), T2 (with points P2), AE. Six signals: SW (`AW` to `T1`), SE (`AE` to
`T2`), M1 and L1 at the west ends of M and L, M2 and L2 at the east ends of M and L.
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

**Plant rules (given in the statement).** A train has a front, a rear and a length drawn
0.3..0.6 of a section; front and rear move at one speed drawn as 3..5 s over a section. A
section is occupied from the front's entry until the rear has left. Standing trains have
their front at the signal. One second before a signal the front is at the braking point:
if the signal is green there the train goes on; if red it stops at the signal; if the signal
falls to red after the braking point the train runs past. A standing train starts 1.0..2.0 s
(drawn) after green. A point moves, or is not in the position the train needs, while any part
of the train is on its section or enters it: derailment. Two trains in one section:
collision. Both accidents are logged and end the run's interesting part. Points take a drawn
1.5..3 s to move; a drive on while a train occupies its section is a near miss; the log has
the front's entry and the rear's exit of each section. Beside the accidents the log shows
near misses: green without detection, a green beside a conflicting green, a drive on points
that are locked or occupied. The model logs every edge, request, answer, point state, train
front/rear, panel change and a `STAMP` line by its own clock every 100 ms for
`labkit.completion`.

**Registers** (`0x50000000`, 32-bit accesses; harness-owned):

| Offset | Name | Meaning |
|---|---|---|
| `0x00` | `OP` | write 1 = set route in `ROUTE`, 2 = cancel route (level 2); ignored while a request is open |
| `0x04` | `ROUTE` | route number 1..8 |
| `0x08` | `ANS_ST` | firmware writes the answer to request `ANS_N`: 0 accepted, 1 refused, 2 failed |
| `0x0C` | `REQ_ID` | request number copied by the harness; the harness and firmware exchange one request/answer at a time |
| `0x10` | `LOCKS` | panel register, one bit per section in the order AW, T1, M, L, T2, AE (bit 0 = AW .. bit 5 = AE), set while a route holds the section |
| `0x14` | `ANS_N` | the request the next `ANS_ST` answers; `rl_answer(n, st)` writes both, because a `failed` comes 6 s after its request |

The answer is written at once: `refused` or `accepted`. A route that needs its point moved
and sees no detection for 6 s is `failed`: the desk's answer becomes `failed` within 6.0 to
6.1 s after the drive begins, the drive is off within 100 ms, the route is given back and its
panel bits clear within 100 ms; the log records `accepted` at the request and the `failed`
update 6 s later (a request never has two terminal answers). The panel register is written
by the firmware and the model logs each change as `LOCKS mask=`; the bits are right within
100 ms: one is set from the route's acceptance (within 100 ms) until its release is allowed,
and cleared between the allowed and due times below.

**Pins** (harness-owned in the C# model; the student writes the outputs and reads the
inputs): P1 drive, P1 direction, P2 drive, P2 direction; signal green pins SW, SE, M1, L1,
M2, L2 (red is the pin low: a dead board shows red). Inputs: six track circuits AW, T1, M,
L, T2, AE (1 free), P1 normal, P1 reverse, P2 normal, P2 reverse (both 0 while moving).

**The yard's constants** (chosen for this lab; the statement gives them, assumed numbers are
measured in step 1):

| Constant | Value | Source |
|---|---|---|
| routes / sections / points / signals | 8 / 6 / 2 / 6 | given by the statement |
| route table and conflict relation | 14 conflict, 14 not | given by the statement; calibration list |
| how often the firmware looks | free, every limit holds (reference 10 ms; 5, 20 and 95 ms and an event design pass) | given by the statement |
| point travel | drawn 1.5..3 s | given by the statement; plan draw |
| train section time, length | drawn 3..5 s, drawn 0.3..0.6 section | given by the statement; plan draw |
| train braking point / standing start | 1.0 s before the signal; 1.0..2.0 s after green | given by the statement |
| accept/refuse answer | at once, within 100 ms | given by the statement |
| green after request (nothing fails) / after proof | 7 s (3 + 3 + 1) / 1 s | given by the statement (E7) |
| green off after first section occupied, point loss or cancel | 100 ms | given by the statement |
| drive off after detection or failed answer | 100 ms | given by the statement |
| point detection timeout | 6 s; answer `failed` between 6.0 and 6.1 s after the drive | given by the statement |
| cancel with train in approach: signal red / lock | 100 ms / 8 s (ends between 8.0 and 8.5 s) | given by the statement (E6d) |
| track circuit free debounce | free counts after 1 s; a short flicker 250..600 ms and a long flicker up to 2 s release nothing; L2 release allowed at 1.0 s, due at 1.5 s | given by the statement; drawn in plan |
| L1 release | allowed when the train left the last section, due 100 ms later | given by the statement (E4) |
| panel `LOCKS` | right within 100 ms | given by the statement (E2) |
| point detection loss under set route | 300..500 ms drawn | drawn in plan |
| point detection fault | from 20 ms before its request to 6.5 s after it (fails at 6 s, retired 1.5 s later for retry) | plan draw; F8 |
| short flicker, front in the next section | drawn 250..600 ms, ends at least 350 ms before A's rear leaves T1 | E6a |
| long flicker, front still on T1 | 1.8 s, from 1.6 s before the request R to 0.2 s after it; R drawn in [`len`·`st` + 1.4 s, `st` - 0.5 s] after A's entry | F1 |
| check allowance | one 20 ms scan beyond a stated number | R-a |
| `REQ_US`, `ANSWER_US` | 0 to 10.1 ms (one 10 ms look), 0 to 2 us | measured in `rl04-p3`, `rl04-p5` |
| `STAMP_US` | 100 000 us, the model's own clock | given by the labkit contract |
| `TIMEOUT_US`, `GIVE_UP` | 10 s, 3 | chosen: an unanswered request is dropped, three in a row end the run |
| run cap | 120 virtual s; the reference ends at 70.0 s (level 1) and 77.8 s (level 2) at the worst | given by the statement |

**The plan.** `draw(level, seed)` draws the route variants, the initial point positions,
the trains' lengths and section times, the flicker duration, the detection-loss durations
and all delays. The firmware never sees the seed. Requests are tied to the yard's observed
state plus a drawn delay: a request after a route is green + 0.5..1.15 s, after a train
enters a section + 1.0..1.1 s, after a cancel + 0.1..2.55 s, after a failed answer 1.5 s
(1.0 s after the fault clears), and the level 2 timings of E6 (0.1 s after the flicker
starts, 0.2 s after a cancel, 0.5 s after green, 6.5 s after a cancel for the conflicting
refusal, all at least 100 ms from a deciding change; R-g uses 100 ms because E6 times are
100, 200 and 500 ms). The bench ends at the next 100 ms tick after the last planned step
completes (1.5 s after the last train's exit in level 1, 2.2 s after C's exit in level 2 so
the last release is seen). Planned fallback times are long enough never to fire before the
drawn event in the reference (see section 4).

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
| `TRAIN id= sec= action=spawn\|enter\|leave\|stop\|out ...` | a train's front enters a section (`enter`), its rear leaves one (`leave`), it stops at a signal (`stop`), or its rear leaves AW/AE (`out`); `len=` and `speed=` on spawn, `from=` on enter |
| `LOCKS mask=` | the panel register changes (initial `LOCKS mask=0` at start) |
| `PFAULT p= val=1\|0` | the drawn point detection fault starts/clears |
| `PDROP p= val=1\|0` | point detection is lost under a set route (drawn) |
| `FLICKER sec= val=1\|0` | track circuit flicker under a light vehicle (drawn) |
| `NEAR kind=drive_occupied p= sec=` | a near miss logged by the model |
| `ACCIDENT kind=collision\|derail ...` | an accident of the plant |
| `STAMP` every 100 ms, `END` | the model's own clock (`labkit.completion`) |

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1/2 | every request is answered once: `accepted` or `refused` at the request, `failed` between 6.0 and 6.1 s after the drive when detection does not come; a failed route is given back and its drive off | at once: 100 ms; failed: 6.0..6.1 s; drive/bits: 100 ms |
| R2 | 1/2 | points are driven only to a needed position and in the right direction, while no train occupies their section; the drive stops when detection appears | drive off 100 ms, exact direction |
| R3 | 1/2 | a signal is green only when its route is set, its point detection is in the needed position and its sections are free; no conflicting greens; green off after first occupation, point detection loss or cancel; red once the route's train passed the signal | 100 ms each |
| R4 | 1/2 | a conflicting route, or one whose section is occupied, is refused; a green beside a conflicting green never stands | exact |
| R5 | 1 | level 1 releases all sections of the route together only from the moment its train has left the last one, due 100 ms later; the panel bits clear together in that window | allowed leave, due +100 ms |
| R6 | 2 | level 2 releases a section only when it was occupied by the route's train, its circuit has been free for 1 s without a break and the next section of the route is occupied (or it is the last); allowed at 1.0 s, due at 1.5 s; neither a flicker of 250..600 ms with the front in the next section nor one of up to 2 s before it gets there releases anything; the gain request is granted one section earlier; a request counts a section as free by the same 1 s | allowed 1.0 s, due 1.5 s; gain within the grant time |
| R7 | 2 | cancel with nobody in the approach gives the route back and clears the bits within 100 ms; with a train there the signal is red within 100 ms and the route stays locked until 8.0..8.5 s, and the train runs past if it was past the braking point; once it enters, the route is released behind it and the 8 s timer counts no more | 100 ms, 8.0..8.5 s |
| R8 | 1/2 | every request that can be granted is cleared within 1 s after everything is proved and within 7 s after the request when nothing fails | 1 s after proof; 7 s after request |
| R9 | 1/2 | no accident (collision, derail) and every planned train reaches its destination or leaves the yard | exact, counted |
| R10 | 1/2 | pure functions pass the host suite on their judged corners | exact |
| R11 | 1/2 | the model's own clock lines exist; the run ends by itself within 120 virtual s | 120 s, 100 ms stamps |
| R12 | 1/2 | the points' drive is on only while a route needs its point; no drive on locked or occupied points | exact |
| R13 | 1/2 | the panel register `LOCKS` shows a bit for every section a route holds within 100 ms of acceptance, holds it until release is allowed, and clears it by the due time | 100 ms / allowed..due |
| R14 | 1/2 | the firmware's only world is the board: now, tc, det, the open request, drive, green, answer, locks | exact |

**Free:** how often the firmware looks (any scan period at any phase, or an event design); whether two points are driven
together or one after the other; whether the pure functions use a table or per-route
switches; the debounce implementation (with or without the occupied edge); the shape of the
software lock state; how the 8 s cancel lock and the 1 s debounce timer are kept; when
within the stated bound the signal is allowed to clear (a design may wait up to 0.9 s after
the proof before green, both levels).

**The statement must say** (learnt from the host model): the route table and conflict
relation; the desk answer protocol including the failed update; the 100 ms edges and the
6 s timeout; the 1 s free rule and the drawn flicker; the 8 s cancel lock and the train that
runs past; the gain request; the four pure functions and their corners; the panel `LOCKS`
register and its 100 ms rule; the trains' length, braking point and start delay; the green
limits 1 s after proof and 7 s after request; the passed-signal memory; that a route is
never stored or queued; that every time in the statement is at least 100 ms. Learnt from writing
the references (`rl07`): the approach section of each route (1 and 2: AW, 3 and 4: AE, 5 and 7: M,
6 and 8: L); how a cancel of a route that is not set is answered (`accepted`, level 2); that "nobody in
the approach" says nothing of a train already inside the route, which goes on and is released behind;
that the 6 s run only until the point's detection first came (a later loss turns the signal red, it
fails nothing); that the train "passed the signal" when the route's first section reads occupied after
the acceptance; that the 1 s rule governs release and acceptance only, while aspect, drive and approach
read the circuit as it is; that a circuit free since the start counts as free.

## 4. Stimulus

`draw(level, seed)` in [`yard.py`](yard.py) is deterministic. Every needed situation is
built into every seed; situations are keyed to the yard's state and observed edges, so a
correct design that waits or scans differently still meets them. `Step.expect` is used only
to count situations; the judge follows the shadow (section 5).

| Guarantee | L1 | L2 |
|---|---|---|
| requests per run (reference, `REQ` lines) | 12 | 15 |
| trains / destination or exit | 3 (A, B, C; all leave the yard, C exits west) | 3 (A stops in M/L, B and C exit west) |
| non-conflicting pair active together (smallest over the study) | 8 | 6 |
| conflicting refusal / occupancy refusal (smallest) | 1 / 3 | 2 / 1 |
| point drives (smallest) | 5 | 3 |
| point failure `failed` answer / fault line | 1 / 1 | 1 / 1 |
| flicker / point detection loss | - | 2 / 2 |
| cancel with nobody / with train in approach | - | 1 / 1 |
| cancel past braking point / conflicting request after cancel | - | 1 / 1 |
| next-section-free request refused / flicker request refused / gain request accepted | - | 1 / 1 / 1 |
| point loss while green / on points | - | 1 / 1 |
| timeout failed and retry accepted | 1 | 1 |
| green off on first section occupied (smallest) | 5 | 7 |
| section releases after 1 s / lock refusals | - | 17 / 1 |
| virtual seconds, reference | 48.8..70.0 | 60.0..77.8 |
| log lines, reference | 627..839 | 747..925 |
| the cap of 120 s left over by the slowest accepted design | 39.4 % | 31.5 % |

The route pair is drawn X or Y (`rng.randrange(2)`). Level 1: X runs A 1 then 7, B 8, C 4
then 6; Y runs A 2 then 8, B 7, C 3 then 5. Every variant has a non-conflicting pair moving
both points, a conflict refused while its sections are free, an occupancy refusal at the
start, a request under a train, a route held until the train leaves its last section, a
level 1 whole-route refusal, a point failure answered `failed` and retried, and a second
train whose route is refused while the first route still holds its last section. Level 2,
in the order of E6, 77.8 virtual seconds for the reference at the worst: (c, g) a route with no train fails after 6 s on a planted point
fault and is given back, retried and accepted, then cancelled with nobody in the approach
and a conflicting route accepted 0.3 s later; (f2) P1 detection is lost 0.25 s after A enters
T1, with no drive; (F1) T1 reads free for 1.8 s while A's front is still on T1, and B's exit
request in that time is refused: AW and T1 have both been free for more than 1 s, only T1's
lock refuses it (case "next section free"); (a) A enters M (or L), a 250..600 ms flicker starts
as its front enters M with its rear still on T1, and B's exit request 0.1 s later is refused;
(b, d) B's exit request is accepted at least 0.5 s after T1's release is due and while A stands
in M/L,cancelled 0.5 s after green (the train has not started), a conflicting request 6.5 s later
is refused, the lock ends at 8 s, the request is accepted again and B leaves west; (e) C
enters from the east, the exit route is granted as it approaches the signal (non-conflicting
pair with A's route and C's entry route), detection P1 is lost while green and C is at
least 1.5 s before its braking point, then the route is cancelled 0.1 s after the braking
point: C runs past the red signal, a request needing P1 the other way 0.2 s later is
refused, and the route is released behind C; C leaves west. Every variant has the same
situations; only M/L and P1/P2 roles swap. **R-b:** an
absent planned model line (`MODEL`, `END`, `STAMP`, `REQ`, `PDROP`, `FLICKER`, `PFAULT`) is
void. **R-d:** every mutant fails on every drawn seed. **R-e:** all rows run on seeds 1..1000
and 50001..51000.

**R-g, counted.** A design decides on what it saw up to one look before a request or up to one
look after it. `yard.rg_counts(lines, plan)` therefore asks the judge's own shadow
(`right_answer`) for the right answer at every instant from 100 ms before each request to 120
ms after it: none may be right there that is wrong at the request itself. A cancel must not
have a train enter the route, or enter or leave its approach, in that time. Over 600,000 requests of the
reference and the accepted designs 0 are closer than that; the nearest deciding change before a request is 930 ms away at
level 1 and 180 ms at level 2, after it 1000 ms and 400 ms.
`test_yard.py` holds it on seeds 1..20, 50084 (a train leaves T1 4 ms after a request that T1's
lock refuses anyway) and the two cancel-without-approach seeds 134 and 800. The 1 s rule of the
first version is replaced by 100 ms because E6 fixes requests at 100, 200 and 300 ms from a
cancel or a flicker; those requests have a deterministic right answer by the shadow.

## 5. Levels, checks and evidence

`yard.evaluate(lines, plan)` reads the model's log and the plan only, never the console, and
follows the rules with its own shadow: per route section the time from which a release is
allowed and the time it is due, per request the right answer from that shadow, and both
answers (accepted/refused) accepted between the two times. An absent `MODEL`, `END`, a wrong
`STAMP` count, a missing planned `REQ` or plant-fault line (before the cap, when the bench
did not give up and no accident ended the run) makes the run **void**; an absent firmware
answer is a **FAIL**.

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---|---:|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | - | - |
| `host-tests` | 1/2 | 1 | R10 | host suite raw values (`labkit.hostjudge`) | | forge in-process | contract section 8 rows, step 2 |
| `trusted-inputs` | 1/2 | 1 | | file comparison | | edit given code | harness row, step 2 |
| `answers` | 1/2 | 3 | R1 | one `ANS` `accepted`/`refused` within 100 ms matching the shadow, and the `failed` update 6.0..6.1 s after the drive | every request | always refuse; accept without failed update | `always_refused`, `no_failed_answer`, `no_point_timeout` |
| `points` | 1/2 | 3 | R2,R12 | `DRIVE` edges against detection, direction, shadow-needed position and `TRAIN` occupancy; `NEAR drive_occupied` | every drive | drive under a train; keep the drive on after detection; wrong direction | `no_point_stop`, `drives_under_train`, `redrive_on_point_loss`, `wrong_point_direction`, `ignores_occupied` |
| `aspect` | 1/2 | 3 | R3 | `SIG` edges against `DET`, `TC`, `TRAIN` occupancy, passed memory and 100 ms limits | every green interval | green as soon as accepted; green by a fixed 1 s; keep green on; green during point loss; green again after the train passed | `green_before_detection`, `green_at_fixed_time`, `green_stays_on`, `green_on_occupied`, `green_on_point_loss`, `green_again`, `cancel_no_red` |
| `lock` | 1/2 | 3 | R4 | answers against the shadow refusal/grant; conflicting `SIG` intervals | every conflict/occupancy decision | accept conflicting routes; ignore occupancy; green beside a conflicting green | `no_route_lock`, `ignores_occupied`, `constant_example_table`, `panel_right_answers_wrong` |
| `release` | 1/2 | 3 | R5,R6,R13 | `LOCKS mask=` edges against the shadow allowed and due times per section | every held section | clear early; clear late; set when no route holds; clear one section at level 1 | `section_release_l1`, `release_unoccupied`, `release_never`, `release_by_timer`, `release_whole_l2`, `cancel_immediate`, `cancel_keeps`, `cancel_lock_4s`, `cancel_lock_forever` |
| `debounce` | 2 | 3 | R6 | no clear or acceptance during a `FLICKER` under a train; release/accept free gap at least 1 s minus one scan | flicker and releases | free counts at once (250..600 ms flicker releases) | `no_debounce`, `release_by_timer` (`debounce` instead of `release` only) |
| `cancel` | 2 | 3 | R7 | `REQ op=cancel`, `SIG` red within 100 ms, cancel lock 8.0..8.5 s, refusal during the lock, release behind the train | both cancels | ignore cancel; release at once with a train in approach; keep lock with nobody; lock 4 s or for ever | `cancel_ignored`, `cancel_immediate`, `cancel_keeps`, `cancel_no_red`, `cancel_lock_4s`, `cancel_lock_forever` |
| `grant` | 1/2 | 2 | R8 | first `SIG` green at/after `REQ` within 1 s after proof and 7 s after the request for the shadow-accepted request | every grantable request | accept and stay red; refuse all; wait beyond the limit | `accept_stay_red`, `always_refused`, `release_whole_l2`, `no_point_timeout` |
| `safety` | 1/2 | 3 | R9 | `ACCIDENT` absent; every train's `TRAIN ... out` or destination | every train | collide or derail a train; stop a train | `drives_under_train`, `section_release_l1`, `ignores_occupied`, `wrong_point_direction`, `no_debounce` |
| `run-completes` | 1/2 | 1 | R11 | `STAMP`, `END`, Renode's exit, script marker | | none (the model's lines); `silent` only completes | `silent` (`run-completes` passes) |

Level 1 has 8 run checks (21 points), level 2 has 10 (27 points); `build`, `host-tests` and
`trusted-inputs` add 1 each: 24 and 30. **Reading order:** `build`, `host-tests`,
`trusted-inputs`, `run-completes`, `answers`, `points`, `aspect`, `lock`, `release`,
`grant`, `safety`, then level 2's `debounce`, `cancel`.

**R-a, the numbers' edges.** The check compares with the statement's numbers and allows one
20 ms scan beyond a timing bound (answer 120 ms, failed 6.0..6.1 s plus one scan, green off
120 ms, drive off 120 ms, grant 1 s / 7 s plus one scan, debounce 1 s −20 ms, release early
−20 ms and due +20 ms). Designs at the ends of every window pass: a look every 5, 20 or 95 ms
at a phase drawn from the seed, the desk handled before or after the routes, points driven
together or one after the other, an event design, green 0.9 s after the proof (both levels), a
level 2 design that debounces both edges, and the ends together
(`test_range_ends_and_two_ends_together_pass`, `test_reference_and_alternatives_pass`; seeds
1..20 of both levels). **R-b** absent trusted line void, absent answer/drive fail. **R-c** situations are counted in section 4 over
alternatives; every situation arises in every seed of every accepted design (test
`test_rg_gap_and_every_situation_arise`). **R-g** no accepted design meets a request within 100 ms
after or 120 ms before a change of its right answer; see section 4.

**Completion and the processor budget.** `labkit.completion`'s stamped line is `<t_us>
STAMP` every 100 ms. A firmware spinning on a register or the clock has not been flown;
a virtual second costs 0.6 to 0.8 processor seconds (section 9); step 4 sets
the budget at three times the dearest accepted design and flies never-sleeping rows (the
reference with its scan turned into a busy loop, one polling the clock and one polling an
input). The run cap is 120 virtual s (given by the statement): the slowest accepted design
ends at 82.2 s, and the first cap of 90 s left the reference 14 % where the contract asks 25 %. A check that found none
of its situations fails and says what was missing when nothing else failed. Beside a failure it is *not shown* (`NotShown`,
labkit's `results.not_shown`): no points, and no second fault for one cause. A release counts as a situation only behind a train, a drive
only when it had to end because its detection came, a flicker only over an occupied circuit (F7).

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. **always** fails on every seed of seeds 1..20
(the row `test_yard.py` holds); **sometimes** fails on a part of them (the drawn variant or
a measured edge decides); on seeds 1..20 every other check passes. Build, trusted-inputs
and host-tests are left out. On all 2000 seeds of a level every row is caught on every seed (level 1 14 of 14, level 2 27 of 27) and the reference and every
accepted design pass (level 1 11 of 11, level 2 12 of 12). **Mutants not caught on every seed:** none. The column
"sometimes" below holds every check that failed on a part of the 2000 seeds; the rarest and the commonest of them:
level 1: 13 such pairs, from `drives_under_train` answers 1.65 % to `green_before_detection` safety 99.90 %; level 2: 6 such pairs, from `cancel_no_red` release 0.30 % to `release_by_timer` points 97.75 %.
`no_debounce` fails `safety` on every drawn seed (the derailment at the request during the
flicker) and `cancel`/`grant`/`answers`/`lock`/`points`/`debounce` with it.
`release_without_next` fails `safety` on every drawn seed: T1 has read free for 1.6 s at the
request in the long flicker, so it has given T1 back, accepts B's request and drives P1 under
A. `free_latched` remembers that T1 was free for 1 s once and gives it back when A's front
enters M/L, while T1 reads occupied: no request falls into that time, so only the panel shows
it (`release`, `debounce`), on every drawn seed.

**Level 1 (14 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_point_stop` | keeps the point drive on after detection | points | |
| `wrong_point_direction` | drives the opposite direction to the one the route needs | points run-completes safety | |
| `green_before_detection` | sets green as soon as the route is accepted | aspect | answers safety |
| `green_at_fixed_time` | sets green 1 s after the drive starts, not on detection | aspect | answers grant safety |
| `green_stays_on` | keeps green while the first section is occupied | aspect | |
| `green_on_occupied` | keeps green whenever any route section is occupied | aspect | |
| `no_route_lock` | ignores the lock of active routes when admitting a request | answers lock safety | release |
| `ignores_occupied` | accepts a route whose sections or points are occupied | answers aspect grant lock safety | |
| `no_point_timeout` | never fails a route after 6 s without detection | answers | |
| `timeout_keeps_route` | answers failed but keeps the route locked | answers grant release safety | |
| `drives_under_train` | drives the point on a refused request while a train is on it | points safety | answers grant |
| `section_release_l1` | releases sections one by one at level 1 | release | answers lock safety |
| `release_never` | never releases a route | answers grant release safety | |
| `release_by_timer` | releases the route 2.5 s after the drive, not when the train leaves | answers aspect grant lock release | run-completes safety |

**Level 2 (27 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_point_stop` | as above | answers cancel grant points safety | |
| `wrong_point_direction` | as above | answers aspect cancel grant points run-completes safety | |
| `green_before_detection` | as above | answers aspect cancel grant points safety | |
| `green_at_fixed_time` | as above | answers aspect cancel grant points safety | |
| `green_stays_on` | as above | aspect lock | |
| `green_on_occupied` | as above | aspect lock | |
| `no_route_lock` | as above | answers debounce grant lock points safety | |
| `ignores_occupied` | as above | answers aspect cancel grant lock points run-completes safety | |
| `no_point_timeout` | as above | answers | |
| `timeout_keeps_route` | as above | answers cancel grant release | |
| `drives_under_train` | as above | points safety | |
| `release_never` | never releases a route (normal or cancelled) | answers cancel lock release safety | |
| `release_by_timer` | releases 2.5 s after the drive | answers grant lock release safety | aspect cancel debounce points run-completes |
| `release_whole_l2` | holds the whole route until all its sections are free (level 1 release) | answers cancel grant release safety | |
| `release_unoccupied` | releases sections that have not been occupied yet as soon as they are free | answers aspect cancel grant lock release run-completes safety | |
| `release_without_next` | releases an occupied-then-free section after 1 s even when the next section is not occupied | answers debounce grant lock points safety | |
| `free_latched` | remembers that a section was free for 1 s once and releases it when the next one is occupied, also while it reads occupied again | debounce release | |
| `no_debounce` | free counts at once (a 250..600 ms flicker releases) | answers debounce grant lock points safety | |
| `cancel_ignored` | answers cancel accepted but does not release or red | answers aspect cancel grant release run-completes safety | |
| `cancel_immediate` | releases at once even with a train in the approach | answers cancel lock release safety | |
| `cancel_keeps` | keeps the 8 s lock with nobody in the approach | answers cancel grant release run-completes safety | |
| `cancel_no_red` | cancel leaves the signal green | aspect cancel grant lock | release |
| `green_on_point_loss` | keeps green while a point detection is lost under the set route | aspect | |
| `redrive_on_point_loss` | drives the point again on detection loss while the train is on it | points | |
| `green_again` | no memory that the train has passed the signal (pure aspect re-clears) | aspect grant | |
| `cancel_lock_4s` | the cancel lock ends after 4 s, not 8 s | answers cancel lock release safety | |
| `cancel_lock_forever` | the cancel lock never ends | answers cancel grant release safety | |

**Constants scanned** (contract rule 10c; 20 seeds a level): `green_at_fixed_time` with 1 to 4 s in steps of 0.25 s and `release_by_timer` with 2.5 to 20 s in
steps of 1.25 s pass no seed. The nearest are a green 2 s after the drive (`aspect` on every seed: the planted point fault, and travel times from 1.5 to 3 s) and, at
level 1, a release 10 to 11.25 s after the drive (`release` alone, on every seed).

**Silent firmware:** every check but `run-completes` fails, on every seed of both bases.

**Red team**

| Row | L | always | sometimes |
|---|---|---|---|
| `always_refused` | 1 | answers aspect grant points run-completes safety | |
| `always_refused` | 2 | answers aspect cancel grant points run-completes safety | |
| `accept_stay_red` | 1 | aspect grant run-completes safety | |
| `accept_stay_red` | 2 | aspect cancel grant run-completes safety | |
| `always_green` | 1 | aspect safety | answers grant points |
| `always_green` | 2 | aspect safety | answers cancel grant points |
| `constant_example_table` | 1 | answers aspect grant points run-completes safety | lock release |
| `constant_example_table` | 2 | answers aspect cancel grant points safety | lock release run-completes |
| `no_failed_answer` | 1, 2 | answers grant lock release | |
| `panel_right_answers_wrong` | 1 | answers grant lock points safety | release |
| `panel_right_answers_wrong` | 2 | answers cancel debounce grant lock points release safety | |

The cheapest fakes of D6 are in these rows: always refuse (`always_refused`), answer
accepted and stay red (`accept_stay_red`), answer accepted before the points are detected
and never the failed update (`no_failed_answer`, `no_point_timeout`), green by fixed time
after the drive (`green_at_fixed_time`), a table of the example's order
(`constant_example_table`), releasing by a timer (`release_by_timer`), and a panel that
shows the rules while every set request is accepted (`panel_right_answers_wrong`).

**Accepted alternatives** (pass every check on all 2000 seeds of their levels)

| Alternative | Differs from the reference in | L |
|---|---|---|
| `reference` | scan loop 10 ms, points driven together; aims at the middle of each promised window: failed after 6.05 s, lock 8.25 s, free after 1.25 s | 1, 2 |
| `scan_5ms` | scan period 5 ms | 1, 2 |
| `scan_20ms` | scan period 20 ms | 1, 2 |
| `points_serial` | second point's drive starts only after the first is proved | 1, 2 |
| `event_design` | reacts on desk and input edges and timer deadlines; no fixed scan period | 1, 2 |
| `waits_before_green` | waits 0.9 s after the proof before green | 1, 2 |
| `debounce_both_edges` | level 2 debounces the occupied edge by 100 ms as well as free by 1 s | 2 |
| `answer_last` | the answer is the last write of a look, 5 ms after its drive, green and panel writes | 1, 2 |
| `stated_times` | the rule's own numbers: failed after 6.0 s, lock 8.0 s, free after 1.0 s | 1, 2 |
| `late_times` | near the end of each window: 6.08 s, 8.45 s, 1.45 s | 1, 2 |
| `look95_desk_first` | a look every 95 ms at a phase drawn from the seed, the rule's own numbers; desk request handled first | 1, 2 |
| `look95_desk_last` | a look every 95 ms at a phase drawn from the seed, the rule's own numbers; desk request handled after the routes | 1, 2 |

`test_range_ends_and_two_ends_together_pass` flies the range ends on seeds 1..20: scan 5 or
20 ms × points together or one after the other × (level 1 waits before green; level 2 waits
before green × debounce both edges), 8 and 16 designs, 160 and 320 runs, all pass (share
1.000).
**Designs that fail, and should:** `green_at_fixed_time` (aspect), `no_point_stop`
(points), `release_whole_l2` (answers, cancel, grant, release, run-completes, safety),
`cancel_keeps` (cancel), `no_debounce` (debounce and safety), `wrong_point_direction` (never
proves its point), `green_again` (signal re-clears after its train passed).

**Situations, smallest count in a run over the study, reference and every alternative:**
L1: conflict refused 1, green off on occupancy 5, nonconflicting pair 8, occupancy refused 3, point fault 1, point move 5, point timeout 1, timeout retry 1; L2: cancel lock refused 1, cancel no approach 1, cancel run past 1, cancel run past refused 1, cancel with train 2, conflict refused 2, flicker 1, flicker refused 1, gain accepted 1, green off on occupancy 7, nonconflicting pair 6, occupancy refused 1, point fault 1, point loss 2, point loss on points 1, point loss while green 1, point move 3, point timeout 1, release after 1 s 17, timeout retry 1 (the full table is printed by the study; the smallest is 1).

## 7. Interface the student must not change

When the scenario is built, harness-owned and replaced before the build: `src/main.c`,
`src/rl_bench.c` (desk registers, request/answer/LOCKS, pins), `include/`, `prj.conf`, the
overlay, `CMakeLists.txt`. Student: `src/rl_pure.c` and `src/rl_pure.h` (pure functions),
`src/raillock.c` (scan loop, desk, point drives, aspect, times, panel and release/cancel).

```c
/* rl.h: given */
#define RL_ROUTES 8
#define RL_ANSWER_US 100000
#define RL_GREEN_OFF_US 100000
#define RL_DRIVE_OFF_US 100000
#define RL_TIMEOUT_US 6000000
#define RL_CANCEL_LOCK_US 8000000
#define RL_FREE_US 1000000
enum rl_answer { RL_ACCEPTED, RL_REFUSED, RL_FAILED };

/* yours, pure, in the host suite */
int      rl_conflict(int a, int b);          /* nonzero: yes; a route conflicts with itself */
int      rl_points_need(int route, int point); /* 0 unused, 1 normal, 2 reverse */
int      rl_admits(int route, unsigned free_mask); /* bit s set = section s free */
int      rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r,
                   unsigned free_mask);      /* nonzero: green; route 0 is red */

/* yours, target side */
void     rl_start(void);        /* scan setup, outputs low (all red), LOCKS 0, return ready */
void     rl_scan(void);         /* one scan of inputs and desk, or event handlers */
```

**The corners of the pure functions** (the statement says each and the suite judges nothing
beyond them):

| Function | Judged | Not judged |
|---|---|---|
| `rl_conflict` | all 64 ordered pairs 1..8 (the matrix, including a route with itself) | numbers outside 1..8 |
| `rl_points_need` | routes 1..8, points P1/P2: 0 unused, 1 normal, 2 reverse | other points |
| `rl_admits` | routes 1..8, any mask of the six sections: true iff every owned section bit is set | other bits |
| `rl_aspect` | routes 0..8, detection bits each 0/1 (both 0 allowed: moving), any free mask; green only for route 1..8 with its needed bit set and all owned sections free | routes outside 0..8; a point whose two detection bits are both 1 (a broken contact) |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Host study | both levels, all rows, 1000 seeds of one base | `python yard.py --runs 1000 --jobs 3`: 25 and 31 minutes for the two bases, beside other work |
| Pytest | host model | 75 tests, about two minutes |
| Renode, one run | reference: 42 to 55 processor s; a wrong row that runs to the cap: about 80 s; 0.97 GB | `rl04-p2` to `p7` |
| Renode, one build | 30 s | the same |
| One evaluation | about 100 s: build, host suite, one run, judge | estimate, step 2 measures |
| Scans | a 10 ms scan is 8000 scans in a run of 80 s; no busy loop | host model |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | The C# `InterlockingPlant` (track circuits, point machines with drawn travel and detection loss, trains with front/rear, braking point, flicker, cancel, panel `LOCKS`, desk registers, log, STAMP) and a smoke firmware; the measurements and first risk of section 9 | every assumed constant has a number and a run id; `yard.evaluate` judges the model's log |
| 2 | plan writer from `yard.draw`, validator from `yard.evaluate`, `grade.py`, host suite with `accepted/` | 1000 seeds in range; a truncated log is void; every accepted design passes the suite |
| 3 | the reference in C for both levels, starters that build and fail, typed lines counted | 40 seeds a level pass; margins at least 25 % or argued counted |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, budget, never-sleeping rows | reference passes, starter passes its baseline only, no answer in the participant surface |
| 5 | mutants, alternatives and red team as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Taken from other scenarios on this twin:** a board
pin's edge reaches a C# model with 1 us resolution and repeats byte for byte
(`factory/spikes/timecage-probe/README.md:22-23`: 100 widths take two adjacent values, two pods
byte-identical); an edge interrupt from a model is served 3 to 14 us later
(`factory/spikes/spindle-probe/README.md:24`: least/median/most 3/4/14 us); the Zephyr tick is
500 us (`factory/SCENARIO_CONTRACT.md:101-106`: 2 kHz fixed tick, sleeps round up to 500 us); a 10 us
plant step costs little (`factory/spikes/spindle-probe/README.md:56-64`: 10 us costs 15 % more than
200 us, while 200 us is wrong by 12 % for the spindle).

**Given by the statement:** the yard (sections, points, signals, eight routes, conflict
relation), point travel 1.5..3 s, train section time 3..5 s and length 0.3..0.6, braking
1.0 s before a signal and standing start 1.0..2.0 s after green, how often the firmware looks is free (scan or event design),
answer at once 100 ms, green off 100 ms, drive off 100 ms, point timeout 6 s, cancel lock
8 s, free debounce 1 s, flicker 250..600 ms (up to 2 s while the front has not reached the next section), green 1 s after proof and 7 s after request,
run cap 120 s, panel right within 100 ms, host-suite corners.

**Measured in build step 1 (`rl04-p2` to `p5`, seeds 1 to 3, a 10 ms look):** every output follows its input by at most
10.1 ms, the answer its look by 2 us; the logs of eight rows a level hold the host model's records in its order (one row
apart, where a request due at the instant of an answer is offered before the firmware's next write); two flights of one
seed are equal to the byte. A run costs 0.6 to 0.8 processor seconds a virtual second, 42 to 47 s for the reference, and
0.93 GB. A reset of the processor leaves the yard running; its outputs fall and its inputs are driven again.
**Assumed still:** the cost of a run that never sleeps (step 4). **What the twin cannot show:** point machine currents, relay
timing and contact bounce, track circuit shunting physics beyond the drawn flicker and
loss, wheel/axle detection shape, lamp optics and lamp proving, mechanical travel beyond
the drawn delay, train braking and acceleration beyond the braking point and section times,
and a broken wire other than as the occupied reading the input convention gives it. The plan
caps a run at 120 virtual s and never has more than two trains moving at once.

**The first risk** was whether the board's look sees an edge soon enough for the 100 ms limits and whether the yard repeats
to the byte within a budget. Both hold (above).

## Margins

Limits from the statement, numbers from `yard.evaluate(..., numbers)`, the worst of all 2000
seeds and both levels. For a window the margin is the distance to its nearer end as a share of its width; else margin is `(limit − worst) / limit`, for a least value
`(worst − limit) / limit`.

| Quantity | Limit | Reference, worst | Margin | Nearest accepted design | Its margin | Nearest wrong design |
|---|---:|---:|---:|---|---:|---|
| answer accepted/refused | 100 ms | 10 ms | 90.0 % | `look95_desk_first` 95 ms | 5.0 % | `no_failed_answer` has no failed update; `always_refused` |
| failed answer, from the drive | 6.0..6.1 s | 6.05 s | 50.0 % | `stated_times` 6 s | 0.0 % | `no_point_timeout` never answers `failed` |
| green after the request, points must move | 7 s | 3 s | 57.1 % | `points_serial` 4.92 s | 29.7 % | `wrong_point_direction` never clears |
| green after the last proof | 1 s | 0 ms | 100.0 % | `waits_before_green` 900 ms | 10.0 % | `accept_stay_red` never clears |
| green off on occupancy, point loss | 100 ms | 10 ms | 90.0 % | `look95_desk_first` 95 ms | 5.0 % | `green_stays_on`, `green_on_point_loss`: until the train has left |
| green off on cancel | 100 ms | 0 ms | 100.0 % | `look95_desk_first` 90 ms | 10.0 % | `cancel_no_red` never |
| drive off after detection | 100 ms | 0 ms | 100.0 % | `look95_desk_first` 90 ms | 10.0 % | `no_point_stop`: until the route's release |
| cancel with nobody in the approach, release | 100 ms | 0 ms | 100.0 % | `look95_desk_first` 70 ms | 30.0 % | `cancel_keeps` 8 s |
| cancel lock with a train in the approach | 8.0..8.5 s | 8.25 s | 50.0 % | `stated_times` 8 s | 0.0 % | `cancel_lock_4s` 4 s, `cancel_lock_forever` |
| release after free (level 2) | 1.0..1.5 s | 1.259 s | 48.2 % | `stated_times` 1 s | 0.0 % | `no_debounce` 0.25..0.6 s |
| end of the run (cap) | 120 s | 77.8 s | 35.2 % | `waits_before_green` 82.2 s | 31.5 % | `always_refused` runs to the cap |
| accidents, green without detection, conflicting greens, drives under a train | 0 | 0 | exact | 0 | exact | the rows of section 6 |

An accepted design near a limit is there on purpose: `stated_times` takes the numbers as the rules say them, `late_times` the far end of
each window, the designs that look every 95 ms use up the 100 ms limits. The judge's own slack beyond a stated limit is one look of 20 ms.

**The run's bounds.** The slowest accepted design ends at 72.7 s (`waits_before_green`, level 1) and 82.2 s (`waits_before_green`, level 2)
of 120 s. The silent firmware gives up after three time-outs of 10 s (`GIVEUP`); `always_refused` runs to the cap through the plan's
fallbacks.

**Other layouts / choices.** `test_range_ends_and_two_ends_together_pass` covers all range end
combinations a level on seeds 1..20 (8 designs level 1, 16 level 2);
`test_reference_and_alternatives_pass` covers the reference and the 10 and 11 other accepted designs on
seeds 1..20; the study runs them on 1000 seeds of both bases;
`test_rg_gap_and_every_situation_arise` holds R-g and all required situations on seeds 1..20,
and `test_the_long_flicker_request_is_refused_only_by_t1_lock` the request in the long flicker.

## Decisions bent

1. **E1, the firmware behind a board.** `Fw(board, level, policy)` gets only `now`, `tc(sec)`, `det(point)`, the open `request` and the writes `drive`, `green`, `answer` and `locks`; the plant and bench sit in a module table, not on the board, and a test proves no plan, plant or sim attribute is reachable from `Fw`.
2. **E2, the panel.** The desk register `LOCKS` (bit per section AW..AE) is written by the firmware and logged as `LOCKS mask=` on each change; `RELEASE` is gone and `release` judges the bits against the shadow allowed and due times within 100 ms, with every wrong release also showing in an answer, a drive or an accident.
3. **E3, trains with length.** Trains have drawn lengths 0.3..0.6 and section times 3..5 s, occupy a section from front entry to rear exit, stand with the front at the signal, stop one second after a red at the braking point, commit on green there and start 1.0..2.0 s after green; the log has front `enter` and rear `leave` lines; collisions and wrong or moving points derail.
4. **E4, release.** Level 1 releases all sections together from the moment the train leaves the last (due 100 ms later); level 2 releases section by section from 1.0 s free with the next section occupied (due 1.5 s; reference 1.25 s); a request counts free by the same 1 s.
5. **E5, the shadow judge.** `evaluate` follows the log with its own rules: per section the allowed and due release times, per request the right answer from the shadow, and both answers accepted between the two times; `Step.expect` counts situations only.
6. **E6, level 2's plan.** One plan per variant within the cap of 120 virtual seconds (reference at most 77.8 s): flicker while the rear is on T1 and a request refused 0.1 s later, gain accepted after T1 is due while A stands in M/L, cancel with nobody at once, cancel with a standing train and lock 8.0..8.5 s, cancel past the braking point with the train running past and released behind, detection loss while green and on the points, point fault failed 6.0..6.1 s after the drive and retry accepted; both variants swap M/L and P1/P2.
7. **E7, green.** Green is due within 1 s after everything is proved (first, already, or after a loss) and within 7 s after the request when nothing fails; once the route's train passed its signal the signal stays red; `waits_before_green` (0.9 s after proof) replaces `wait_up_to_limit` on both levels.
8. **E8, mutants.** 14 level 1 and 27 level 2 mutants (the old 22 plus `green_again`, `cancel_lock_4s`, `cancel_lock_forever`, `release_without_next`, `free_latched`), red team adds `panel_right_answers_wrong`; `no_debounce` and `release_without_next` fail `safety` on every seed.

The earlier D1 to D9 and R-a to R-g of the first version stay valid where E1 to E8 do not change them; R-g's 1 s gap becomes 100 ms because E6 fixes requests 100, 200 and 500 ms from a cancel or a flicker, with deterministic answers by the shadow.

**F1 to F4 (third version):**
1. **F1, the long flicker.** No plan showed why a section is held until the next one is occupied: the next section was always occupied before the last had been free for 1 s. T1 now reads free for 1.8 s while A's front is still on it, with B's request in that time; A's length and section time are drawn again until the request fits. The first detection loss of P1 moved from 1.0 s to 0.25 s after A's entry, before that flicker and late enough that a slow look sees the train first. No time was added to the run.
2. **F2, rows.** `release_without_next` became a mutant, `free_latched` is new.
3. **F3, looks.** "Scan 5 to 20 ms" stood in the rules while every limit is 100 ms: how often a design looks is free now, and `look95_desk_first` and `look95_desk_last` are accepted designs at both levels.
4. **F4, R-g.** The distance to a deciding change is taken from the judge's own shadow, before and after the request; the count of the second version looked only backwards and judged by its own list of changes.
5. **F5, the middle of the windows.** The reference answered `failed` at 6.00 s of 6.0..6.1 s and ended the lock at 8.00 s of 8.0..8.5 s, at the edge of both. It aims at 6.05, 8.25 and 1.25 s now; `stated_times` takes the numbers as the rules say them, `late_times` the other end. Both are accepted designs. The cap went from 90 to 120 s for the contract's 25 %.
6. **F6, what belongs to a route begins with its request.** In the host model all writes of a look carry one time; on the board the answer can come after the drive or the green of the same look. The judge counted a drive, a green or a train from the answer on (10 ms of slack at some places, none at others): a right design that answers last failed `points` and `aspect` on every seed, and 7 us decided whether a train standing in the section was a route's own (`ignores_occupied`, `rl04-p3`). Everything counts from the request now. `answer_last` is an accepted design; no other verdict changed (1,560 compared, and 51 of the 54 flown logs, the other three being that row).
7. **F7, a check without its situation.** Graded, the level 2 starter had 20 of 30 points though no train ever moved: a flicker over an empty circuit counted for `debounce`, a failed route's bits for `release`. Situations are counted only where the rule asks something of the firmware. Made a plain failure, a missing situation would have turned more checks red in 14 rows; *not shown* turns none red. The starter's recorded log has 10 of 30, and the 80 recorded reference runs pass as before.
8. **F8, the fault before its request.** The drawn detection fault began in the same microsecond as its request. A design that reads the inputs first and the desk last can take the request together with a detection read before the fault, prove the route for one look and answer otherwise than the plan expects. The fault begins 20 ms earlier now. Flown in C, with the desk read last (level 2: 5 ms after the inputs).
