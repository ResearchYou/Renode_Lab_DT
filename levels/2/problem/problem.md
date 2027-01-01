# RailLock, level 2: the interlocking that gives back what it may

**This statement is the standard.**

## Story

A single line crosses a passing loop: two approaches, a main track, a loop and two point machines. The desk asks one of eight routes or cancels one; your firmware reads the board and desk and writes drives, six green pins, answers and one panel register. It answers at once, drives the needed point, clears the signal only when proved, and gives route or section only when safe. A circuit may flicker free under a light vehicle, a train in the approach may run past red, and a passed signal stays red; level 2 releases section by section and keeps a cancel lock under a train in the approach.

## What you get

|File|What is in it|
|---|---|
|yours: `src/rl_pure.c`, `src/rl_pure.h`|four pure functions: `rl_conflict`, `rl_points_need`, `rl_admits`, `rl_aspect`|
|yours: `src/raillock.c`|`rl_start`, `rl_scan`: loop, desk, outputs, timers, register values|
|given: `include/rl.h`, `src/main.c`, `src/rl_bench.c`, build files, `tests/`|board header, harness loop, bench, sample suite|

The grader adds its own given files; others ignored. It compiles `src/rl_pure.c` on the host without Zephyr: include only `rl_pure.h`, `rl.h`, standard headers.

`main.c` calls `rl_bench_init()`, `rl_start()` once and `rl_scan()` for ever on the Zephyr main thread (stack 4096 bytes). `rl_start` outputs low, clears the register; `rl_scan` is one scan, may sleep; no interrupt.

|Value|Meaning at this level|
|---|---|
|`RL_ACCEPTED` (0)|accepted, held, or a `cancel` accepted|
|`RL_REFUSED` (1)|refused|
|`RL_FAILED` (2)|later: no feedback within 6 s|

The starter is a working level 1 solution with `TODO(level 2)` marks. Untouched it scores 11/30: passes `build`, `host-tests`, `trusted-inputs`, `aspect`, `lock`, `grant`; fails `run-completes`, `answers`, `safety`, `cancel`; `points`, `release`, `debounce` are not shown.

## Terms

- **section**: AW, T1, M, L, T2 or AE.
- **track circuit**: a section input; 1 free, 0 occupied (broken wire 0).
- **free**: track circuit reads 1.
- **occupied**: reads 0 or holds a train.
- **points**: machines P1 (T1), P2 (T2).
- **normal**: point position via M.
- **reverse**: point position via L.
- **drive**, **direction**: point output; normal/reverse first.
- **detection**, **detection loss**: a point's feedback bits; needed 1 in position; 0,0 moving/faulted/loss.
- **correspondence**: detection 1 in needed position.
- **signal**: pin SW, SE, M1, L1, M2, L2.
- **green**: signal pin 1.
- **red**: signal pin 0 (all red at boot).
- **route**: route-table row 1..8: signal and two sections.
- **set a route**: accept `set`; holds its sections until released.
- **lock**: a route's hold on its sections, shown on panel.
- **conflict**, **conflicting**: share a section; a route conflicts with itself.
- **approach section**: section before a route's signal where its train stands.
- **braking point**: 1 s before a signal; past it a train runs past red.
- **proof**, **proved**: route set, needed detection 1, sections free.
- **panel**: `LOCKS`, bit 0 AW to bit 5 AE, set while held.
- **look**: one `rl_scan`, reading desk and inputs once.
- **flicker**: a drawn interval when a track circuit reads free while a light vehicle is still on the section: 250..600 ms with its front in the next section, or up to 2 s while its front has not reached the next section.
- **cancel**: a request with `op=cancel` for a route; it is always answered accepted, even when the route is not set.
- **lock after a cancel**: with a train in the approach section at the cancel, the route stays locked and red for 8.0 to 8.5 s after the cancel.
- **point loss**: a drawn interval when a point's detection bits read 0,0 while its route's signal is green; the signal goes red within 100 ms and the route does not fail.
- **debounce**: counting a circuit free only after 1 s without a break.
- **train**: front, rear, length 0.3..0.6 section, speed 3..5 s/section, front to rear; **destination**: last section.
- **stand**, **start**: front at signal; moves 1.0 to 2.0 s after green.
- **collision**, **derailment**, **accident**: two trains in one section; point moving/wrong under a train (`ACCIDENT`).
- **near miss**: green without proof, conflicting greens, drive on locked/occupied point; **point fault**: drawn `PFAULT` 20 ms before request, 6.5 s.
- **request**, **answer**, **status**: numbered desk job; `rl_answer` (accepted, refused, failed).
- **release**, **grant** (**grantable**, **cleared**): free held section (clear bit/lock); accept and clear signal in time.
- **allowed**, **due**, **held**: earliest/latest release; locked.
- **passed the signal**: first section occupied at/after request; red after.
- **mask**, **free mask**: six bits; free mask 1 free, `LOCKS` 1 held.
- **bench**, **model**, **twin**, **harness**, **grader**: yard writing `rail.log`; given files/checker.
- **pure function**, **host**: argument-only; grader's computer.
- **firmware**, **starter**, **reference**: your files plus given; initial; solution.
- **seed**, **plan**: drawn number, schedule.
- **clock lines** (`MODEL`, `STAMP`, `END`): first; 100 ms; last.
- **void**, **not shown**, **not judged**: missing trusted line; check with no situation beside failure.
- **latency_us**: microseconds from the latest input edge.
- **run**, **check**: `MODEL`..`END`; scored report row.

## The yard

There are 8 routes, 6 sections, 2 points and 6 signals. West to east:

```text
 west                                                              east
  AW --[SW]-- T1 (P1) --+---- M ----+-- (P2) T2 --[SE]-- AE
                         +---- L ----+
      M1, L1: west ends of M, L (west exits)
      M2, L2: east ends of M, L (east exits)
```

Bits: AW 0, T1 1, M 2, L 3, T2 4, AE 5.

|Route|Name|Sections owned|Point|Signal|Approach|
|---|---|---|---|---|---|
|1|SW>M|T1, M|P1 normal|SW|AW|
|2|SW>L|T1, L|P1 reverse|SW|AW|
|3|SE>M|T2, M|P2 normal|SE|AE|
|4|SE>L|T2, L|P2 reverse|SE|AE|
|5|M>W|T1, AW|P1 normal|M1|M|
|6|L>W|T1, AW|P1 reverse|L1|L|
|7|M>E|T2, AE|P2 normal|M2|M|
|8|L>E|T2, AE|P2 reverse|L2|L|

Routes conflict when they share a section, and a route conflicts with itself. Of 28 pairs of different routes, 14 conflict and 14 do not:

|Route|Does not conflict with|
|---|---|
|1|4, 7, 8|
|2|3, 7, 8|
|3|2, 5, 6|
|4|1, 5, 6|
|5|3, 4, 7, 8|
|6|3, 4, 7, 8|
|7|1, 2, 5, 6|
|8|1, 2, 5, 6|

Not conflicting and grantable now differ: a grant also needs sections free, point still and no set route holding one. Route 7 is for a train in M and route 1 needs M free; with a train in M, 7 is grantable now, 1 not, though they do not conflict. Granted 1 first with M free, 7 is also grantable and the train runs through. Point travel 1.5 to 3 s; a drive under a train is a near miss. A flicker is logged as `FLICKER sec= val=1` and `val=0` with its track circuit edges; a point detection loss is logged as `PDROP`.

## Trains

Three trains run, length 0.3..0.6 of a section, speed drawn 3..5 s over a section, occupying from front entry to rear exit. A standing train has its front at the signal; 1 s before a signal is the braking point: green, it goes on; red, it stops at the signal and waits; red after that point, it runs past. It starts 1.0 to 2.0 s (drawn) after green. A point moving or wrong while any part of a train is on its section or enters is a derailment; two trains in one section collide. Both log `ACCIDENT` and fail `safety`.

## The pins and the desk

Port D outputs: PD0 P1 drive, PD1 P1 direction (0 normal, 1 reverse), PD2 P2 drive, PD3 P2 direction, PD4..PD9 green SW, SE, M1, L1, M2, L2 (low red). Port E inputs: PE0..PE5 circuits AW, T1, M, L, T2, AE (1 free, 0 occupied; broken wire 0 = occupied), PE6/7 P1 normal/reverse, PE8/9 P2 normal/reverse (0,0 moving).

|Offset|Register|Meaning|
|---|---|---|
|`0x00`|`OP`|read: 1 set route, 2 cancel route, 0 none|
|`0x04`|`ROUTE`|read: route 1..8|
|`0x08`|`ANS_ST`|write: 0 accepted, 1 refused, 2 failed, answers `ANS_N`|
|`0x0C`|`REQ_ID`|read: request number|
|`0x10`|`LOCKS`|write: panel bits 0..5|
|`0x14`|`ANS_N`|write: request answered; `rl_answer` writes both|

Model writes `OP`, `ROUTE`, `REQ_ID`; firmware writes there log `BADWRITE`, ignored. One request at a time: `rl_request` returns 1 while open with `n`, `op` (`RL_SET` is 1, `RL_CANCEL` is 2), `route`. A `cancel` request is answered accepted within 100 ms even when its route is not set. Answer `rl_answer(req.n, st)` with that number: accepted or refused within 100 ms of the request. If a moving point's detection never came, write `RL_FAILED` with that number between 6.0 to 6.1 s after drive on, drive off, give route back, bits cleared within 100 ms. Panel bits set within 100 ms of acceptance, held, cleared by due time; every green and drive edge within 100 ms of its cause. A request unanswered for 10 s is dropped; 3 in a row end the run (`GIVEUP`), failing all but `run-completes`. The cancel lock with a train in the approach is 8 s, ending 8.0 to 8.5 s after cancel; the 1 s free rule counts a circuit free after 1 s and release is allowed at 1.0 to 1.5 s after free.

|Prototype|Meaning|
|---|---|
|`uint64_t rl_now_us(void)`|time since boot, us|
|`int rl_tc(int section)`|1 free, 0 occupied|
|`int rl_det(int point, int reverse)`|detection normal (reverse=0) or reverse|
|`int rl_request(struct rl_request *req)`|1 open; fills `n`, `op`, `route`|
|`void rl_answer(uint32_t n, enum rl_answer st)`|answers request `n`|
|`void rl_drive(int point, int on, int reverse)`|direction before drive|
|`void rl_green(int signal, int on)`|1 green, 0 red|
|`void rl_locks(unsigned int mask)`|writes the panel|
|`void rl_bench_init(void)`|given setup, called by main|
|`int rl_conflict(int a, int b)`|yours, pure|
|`int rl_points_need(int route, int point)`|yours, pure|
|`int rl_admits(int route, unsigned int free_mask)`|yours, pure|
|`int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)`|yours, pure|
|`void rl_start(void)`|yours; outputs low, `LOCKS` 0|
|`void rl_scan(void)`|yours; one scan, may sleep|

Main thread. `STAMP` every 100 ms; `END` within 120 s; 150 s processor time (reference 33.5-38.1 s, dearest accepted 46.7 s); wall 450 s. Awake over 60 % fails `run-completes`, looked at 16 pace marks of 7.625 s. A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than 60 % of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. Wall limit is not judged; a jump outside RAM/flash fails at once, naming the address.

## The pure functions

The host suite draws new arguments each run; "Not judged" is never asked; yes = any nonzero.

|Prototype|What it returns|Judged|Not judged|
|---|---|---|---|
|`int rl_conflict(int a, int b)`|nonzero iff share a section, also itself|all 64 pairs 1..8|outside 1..8|
|`int rl_points_need(int route, int point)`|0 unused, 1 normal, 2 reverse|routes 1..8, P1/P2|other points|
|`int rl_admits(int route, unsigned int free_mask)`|nonzero iff all owned bits set|routes 1..8, any mask|bits above 5|
|`int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)`|nonzero iff route 1..8, needed point 1, owned bits free; 0 red|routes 0..8, detection 0/1 (0,0 allowed), any mask|outside 0..8; both detection bits 1|

<!-- example E1 -->
Yard state `free_mask=59` (M occupied), no route set, points normal, still:

```text
pair 1,7: rl_conflict(1,7)=0; granted now: 1=0, 7=1
pair 1,3: rl_conflict(1,3)=1; granted now: 1=0, 3=0
pair 2,8: rl_conflict(2,8)=0; granted now: 2=1, 8=1
pair 5,7: rl_conflict(5,7)=0; granted now: 5=1, 7=1
pair 1,2: rl_conflict(1,2)=1; granted now: 1=0, 2=1
pair 6,8: rl_conflict(6,8)=0; granted now: 6=1, 8=1
```

"Granted now": `rl_admits(route, free_mask)` with no route set, point still.

<!-- example E2 -->
```text
rl_points_need(route 1, P1)=1
rl_points_need(route 1, P2)=0
rl_points_need(route 2, P1)=2
rl_points_need(route 4, P2)=2
```

<!-- example E3 -->
```text
rl_admits(route 1, 6)=1
rl_admits(route 1, 7)=1
rl_admits(route 1, 61)=0
rl_admits(route 1, 58)=0
```

Route 1 owns T1, M (mask 6); 7 adds free AW; 61 misses T1, 58 M.

<!-- example E4 -->
```text
rl_aspect(1,1,0,1,0,63)=1
rl_aspect(2,0,1,0,0,63)=1
rl_aspect(1,0,0,1,0,63)=0
rl_aspect(0,1,0,1,0,63)=0
rl_aspect(7,1,0,1,0,31)=0
```

P1 moving 0,0; route 2 ignores P2; 0 red; 31 has AE occupied.

<!-- example E5 -->
Routes 1 and 8 held together:

```text
routes 1 and 8 held together: mask=54
```

## The rules

Measured from `rail.log`; last column names the check. One 20 ms scan beyond each bound is allowed. Requests never fall so near a change that the answer depends on the look. Each request is answered in the look that sees it; if not grantable it is refused, not queued.

|Rule|What must hold; limit and measured from what to what|Check|
|---|---|---|
|R1|each request answered once, accepted/refused at once; a route whose point moves without detection for 6 s gets the failed update, is given back, drive off. Limit: accepted/refused within 100 ms `REQ` to `ANS`; failed 6.0 to 6.1 s from drive on to `ANS st=failed`; drive off, bits clear within 100 ms|`answers`|
|R2|points driven only to the needed position and direction while no train is on their section; drive stops on detection; an already-correct point needs no drive. Limit: direction exact; drive off within 100 ms of detection|`points`|
|R3|green only when route set, point detected in needed position, all sections free; no conflicting greens; red after first section occupied, detection loss, failed or cancel; stays red once the train passed. Limit: green off within 100 ms of `TC`/`DET` edge, failed or cancel; exact at `SIG`|`aspect`|
|R4|a conflicting route, or one whose section is occupied, is refused; a green beside a conflicting green never stands. Limit: exact at every `REQ` and `SIG` interval|`lock`|
|R6|a section is released only when the route's train has occupied it, its circuit has been free for 1 s without a break and the route's next section is occupied (or it is the last section); neither flicker releases anything; a request counts a section free by the same 1 s rule and gains one section earlier. Limit: allowed at 1.0 s free, due at 1.5 s (window 1.0 to 1.5 s); gain within the request time|`release`, `debounce`|
|R7|a cancel with no train in the approach gives the route back and clears its bits within 100 ms; with a train there the signal is red within 100 ms and the route stays locked until 8.0 to 8.5 s; if the train enters, the lock counts no more and the route is released behind it; past the braking point it runs past. Limit: 100 ms; 8 s lock, 8.0 to 8.5 s from cancel|`cancel`|
|R8|each grantable request clears within 1 s of everything proved and 7 s of the request when nothing fails; after detection loss clears, green within 1 s of new proof. Limit: 1 s proof to `SIG`; 7 s `REQ` to `SIG`|`grant`|
|R9|no accident and every train reaches destination or leaves the yard. Limit: exact; A stops in M or L, B and C leave west at level 2|`safety`|
|R10|pure functions pass the host suite on judged corners. Limit: exact, on the host before the run|`host-tests`|
|R11|model clock lines; run ends by itself. Limit: `STAMP` every 100 ms, `END` within 120 s; budget, busy limit|`run-completes`|
|R12|drive on only while a route needs its point; never on locked or occupied points. Limit: exact at each `DRIVE`|`points`|
|R13|`LOCKS` shows each held section's bit within 100 ms of acceptance, holds it until release allowed, clears it by due time. Limit: 100 ms; allowed to due|`release`|
|R14|the firmware's only world is the board: time, track circuits, detection, open request, drive, green, answer, panel; never the plan or plant|exact|all run checks|

A drawn point fault (`PFAULT`) starts 20 ms before its request, lasts 6.5 s; both detection bits read 0. The 6 s timeout runs only until needed detection first comes; a later loss turns the signal red within 100 ms and fails nothing.

Behind its train a section is given back only when its train occupied it, its circuit has been free for 1 s unbroken, and the next route section reads occupied (or it is last). The 1 s condition exists because a light vehicle's circuit reads free for 250..600 ms while its front is in the next section. The next-section condition exists because a circuit can read free up to 2 s while the front is still on it (the long flicker); releasing after 1 s would forget the vehicle. Neither flicker releases anything. The 1 s rule governs release and acceptance only; aspect, drive and approach read the circuit as it is, and a circuit free since the start counts as free after 1 s from the start. Once a first section is released, a request for a route needing only that section and not conflicting with a still-held one can be granted one section earlier, counting sections by the same 1 s rule.

A cancel looks only at the approach section. With no train there, it gives the route back at once (signal red and bits clear within 100 ms); a train already inside just goes on: "nobody in the approach" says nothing of it. With a train in the approach, the signal goes red within 100 ms and the route stays locked from 8.0 to 8.5 s after cancel, refusing conflicting requests; if the train had passed its braking point it runs past red and enters, the lock counts no more and the route is released behind it under R6; if not, it stops and waits, and with no entry the route is given back at lock end. A cancel of a route that is not set is accepted and does nothing.

<!-- example E6 -->
One train over route 1 (request 5), level 2 reference log: the long flicker (T1 free 1.8 s while A's front is still on T1), the short flicker (T1 free 6.60 s after A's front enters M), and T1 released 1.25 s after T1 last read free:

```text
9440015 REQ n=5 i=4 op=set route=1
9450013 ANS n=5 st=accepted
10950013 TRAIN id=1 sec=T1 action=enter from=AW len=0.47 speed=0.2041
13253013 TC sec=AW val=1
13456020 FLICKER sec=T1 val=1
13456020 TC sec=T1 val=1
15056020 REQ n=6 i=6 op=set route=6
15059956 ANS n=6 st=refused
15256020 FLICKER sec=T1 val=0
15256020 TC sec=T1 val=0
15850013 TRAIN id=1 sec=M action=enter from=T1 len=0.47 speed=0.2041
15850013 TC sec=M val=0
15850013 FLICKER sec=T1 val=1
15850013 TC sec=T1 val=1
15950013 REQ n=7 i=7 op=set route=6
15959947 ANS n=7 st=refused
16210013 FLICKER sec=T1 val=0
16210013 TC sec=T1 val=0
18153013 TRAIN id=1 sec=T1 action=leave
18153013 TC sec=T1 val=1
19409916 LOCKS mask=4
20750013 TRAIN id=1 sec=M action=stop pos=1.0
```

T1 held through both flickers; route 6 refused at 15.056020 s and 15.950013 s. Free at 18.153013 s, T1 releases at 19.409916 s (1.2569 s later); M stays held by A.

<!-- example E7 -->
A cancel with a train in the approach, level 2 reference log: train 2 stands in L (approach of route 6), the cancel comes 0.5 s after L1 went green:

```text
0 TRAIN id=2 sec=L action=spawn dir=W len=0.51 speed=0.2041
20950013 REQ n=8 i=8 op=set route=6
20959898 ANS n=8 st=accepted
23749875 SIG sig=L1 val=1
24249875 REQ n=9 i=9 op=cancel route=6
24259864 ANS n=9 st=accepted
24259865 SIG sig=L1 val=0
30709864 REQ n=10 i=10 op=set route=5
30719800 ANS n=10 st=refused
32509786 LOCKS mask=4
33269800 REQ n=11 i=11 op=set route=6
33279775 ANS n=11 st=accepted
```

L1 red 9.999 ms after cancel; route 5 refused at 30.709864 s during lock; route given back at 32.509786 s, 8.259911 s after cancel (mask 7 to 4); route 6 accepted at 33.269800 s.

Every time in the statement is at least 100 ms; look frequency is free; a 95 ms look still passes, no interrupt needed. Sleep between looks; an empty loop `for (;;) {}` is idle in the emulator and answers nothing; polling keeps it busy.

**Free:** scan period/phase or event design; points together or in turn; tables or switches; debounce with or without the occupied edge; software lock state shape; how the 8 s cancel lock and 1 s timer are kept; clearing up to 900 ms after proof.

## The checks

|Check|Points|What it asks|
|---|---:|---|
|`build`|1|the firmware builds|
|`host-tests`|1|R10: pure functions right on the host|
|`trusted-inputs`|1|the harness's files are unchanged|
|`run-completes`|1|R11: model clock lines; run ends by itself|
|`answers`|3|R1: every request answered once with the right status|
|`points`|3|R2, R12: driven only as needed, never under a train|
|`aspect`|3|R3: green only while the route is proved and free|
|`lock`|3|R4: conflicting and occupied routes are refused|
|`release`|3|R5, R13: the panel holds each section until its release|
|`grant`|2|R8: every grantable request is cleared in time|
|`safety`|3|R9: no accident, and every train gets where it goes|
|`debounce`|3|R6: a flickering circuit releases nothing|
|`cancel`|3|R7: cancel at once, or after 8 s under a train|

30 points. One 20 ms scan beyond each bound is allowed. A red `build`, `host-tests` or `trusted-inputs` ends the run; the rest is "not run". Read top down; one fault may fail several checks. A check whose situation never came up is "not shown" beside a failure and earns nothing; alone it fails, naming what was missing.

## How to run

- Host tests: `bash firmware/tests/run.sh` (`CC=clang` if no `cc`); compiles only `src/rl_pure.c` (or the file given). The grader asks every route, point, mask and drawn `rl_aspect` value.
- Grader: **Run** in the IDE panel; each run draws a new seed. Results: `challenge/output` (IDE) or `/workspace/output` (twin): `report.html`, `results.json`, `rail.log`, `plan.txt`, `build.log`, `host_tests.log`, `console.log`. Only the model writes `rail.log`; console is not judged.

Lines are `<virtual us> KIND fields ...`:

|Kind|Written when|
|---|---|
|`MODEL`|first|
|`REQ n= i= op= route=`|request|
|`ANS n= st=accepted\|refused\|failed`|answer|
|`DRIVE p= val=0\|1 dir=normal\|reverse`|drive edge|
|`DET p= normal= reverse=`|detection edge|
|`POINT p= pos=normal\|reverse\|moving\|mid`|true state|
|`SIG sig= val=0\|1`|green edge|
|`TC sec= val=0\|1`|circuit edge (1 free)|
|`TRAIN id= sec= action=spawn\|enter\|leave\|stop\|out`|train|
|`LOCKS mask=`|panel|
|`PFAULT p= val=1\|0`|fault|
|`PDROP p= val=1\|0`|detection loss|
|`FLICKER sec= val=1\|0`|flicker edge|
|`NEAR kind=drive_occupied p= sec=`|drive under train|
|`ACCIDENT kind=collision\|derail ...`|accident|
|`STAMP`, `END`|clock; last|

From the level 2 reference log:

```text
0 MODEL raillock 1 level=2 seed=1
0 TRAIN id=2 sec=L action=spawn dir=W len=0.51 speed=0.2041
0 TC AW=1 T1=1 M=1 L=0 T2=1 AE=0
0 DET P1_n=0 P1_r=1 P2_n=1 P2_r=0
0 SIG SW=0 SE=0 M1=0 L1=0 M2=0 L2=0
0 LOCKS mask=0
0 REQ n=1 i=0 op=set route=2
10107 ANS n=1 st=refused
100000 STAMP
1060107 PFAULT p=P1 val=1
1070102 DRIVE p=P1 val=1 dir=normal
1070102 POINT p=P1 pos=moving target=normal
11200013 PDROP p=P1 val=1
13456020 FLICKER sec=T1 val=1
71300000 END
```

## What the twin cannot see

Twin misses: point machine currents, relay timing and contact bounce, track circuit shunting beyond drawn readings/loss, wheel/axle detection shape, lamp optics/proving, mechanical travel beyond drawn delay, braking/acceleration beyond braking point and section times, broken wire beyond occupied reading. A reset keeps the yard running, outputs fall, inputs re-driven; cap 120 s, two trains at most.

## Where to start

1. Keep the level 1 checks green; the starter is that solution with `TODO(level 2)` marks. Its 11/30 baseline is in "What you get".
2. Release section by section: a section only after it was occupied, its circuit free for 1 s unbroken and the next section occupied (or last), due at 1.5 s. Turns `release` and `debounce` green.
3. Handle cancel: accept every cancel; with nobody in the approach clear signal and bits within 100 ms; with a train there keep locked 8.0 to 8.5 s, or release behind it once it enters. Turns `cancel` green.
4. For request acceptance and release count a section free only after 1 s unbroken (free from boot counts after 1 s); aspect, drive and approach still read the circuit as it is. Keeps `lock`, `grant`, `aspect`.
5. Keep the signal red once passed, red within 100 ms of point loss or cancel, and green within 1 s of recovered proof; turn `aspect`, `grant`, `safety` green: 30/30.