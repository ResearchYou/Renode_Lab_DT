# RailLock, level 2: the interlocking that gives back what it may

**This statement is the standard.**

## Story

A single railway line crosses a passing loop at a station: two approaches, a main track, a loop and two point machines. The desk asks for one of eight routes or asks to cancel a set route. Your firmware reads board and desk and writes the point drives, six green signal pins, answers and one panel register. It answers each request at once, drives the needed point, turns the signal green only when the route is proved, and gives a route or a section back only when it is safe. A track circuit may flicker free under a light vehicle, a train in the approach may run past red, and a passed signal stays red. Level 2 releases a route section by section and keeps a cancel lock under a train in the approach.

The starter, the firmware you begin with, is a working level 1 solution with `TODO(level 2)` marks. Untouched, it scores 11/30. It passes `build`, `host-tests`, `trusted-inputs`, `aspect`, `lock` and `grant`, and fails `run-completes`, `answers`, `safety` and `cancel`. The checks `points`, `release` and `debounce` are not shown.

## What you get

| File | What is in it |
|---|---|
| yours: `src/rl_pure.c`, `src/rl_pure.h` | four functions that use only their arguments: `rl_conflict`, `rl_points_need`, `rl_admits`, `rl_aspect` |
| yours: `src/raillock.c` | `rl_start`, `rl_scan`: loop, desk, outputs, timers, register values |
| given: `include/rl.h`, `src/main.c`, `src/rl_bench.c`, build files, `tests/` | board header, harness loop, bench, sample suite |

The grader, the program that builds and scores a run, uses its own copy of the given files and builds your three files with it. A change to any other file has no effect. The given files are also called the harness. It also compiles `src/rl_pure.c` on the host, the grader's own computer, without Zephyr, so include only `rl_pure.h`, `rl.h` and standard headers there. The functions in `rl_pure.c` are pure: they use only their arguments.

`main.c` calls `rl_bench_init()` and `rl_start()` once, then `rl_scan()` for ever on the Zephyr main thread (stack 4096 bytes). `rl_start` sets the outputs low and clears the register. `rl_scan` is one scan and may sleep. No interrupt is needed.

| Value | Meaning at this level |
|---|---|
| `RL_ACCEPTED` (0) | accepted, held, or a `cancel` accepted |
| `RL_REFUSED` (1) | refused |
| `RL_FAILED` (2) | failed later: no feedback within 6 s |

## Terms

- **Section**: a stretch of track. There are six: AW, T1, M, L, T2 and AE. Two trains must never be in the same section.
- **Track circuit**: the input that tells whether a section is free. It reads 1 when the section is free and 0 when a train is in it. A broken wire also reads 0, so a fault looks like a train.
- **Free, occupied**: what the section's track circuit reads, 1 or 0.
- **Points**: the place where a track forks, moved by a machine. P1 lies in section T1, P2 in section T2.
- **Normal, reverse**: the two positions of points. Normal leads to the main track M, reverse to the loop L.
- **Drive**: the output that makes the machine move the points. A second output, the direction, says to which position.
- **Detection**: two inputs for each points machine, one for each position. The input of a position is 1 when the points lie there firmly. Both are 0 while the points move, and when the machine has a fault.
- **Signal**: a lamp that tells the driver to go or to wait. Its pin is 1 for green and 0 for red. All six are red after a start.
- **Route**: one of the eight ways through the yard in the route table. It begins at a signal and owns two sections.
- **Set a route**: accept a request for it. From then on the route holds its two sections, until it is released.
- **Release**: the route no longer holds a section. At level 1 both sections are released together, at level 2 each one by itself (R6).
- **Conflict**: two routes conflict when they share a section. They must never be set at the same time.
- **Approach section**: the section in front of the route's signal. The train that will use the route waits there.
- **Proved**: a set route is proved when its points are detected in the position it needs and both its sections are free. Only then may its signal be green.
- **Panel**: a register with one bit for each section. The bit is 1 while a set route holds the section.
- **Desk, request, answer**: the desk asks for a route with a numbered request; your firmware answers it with the same number.
- **Look**: one pass of your code over the inputs and the desk.
- **Braking point**: the place 1 s before a signal. A train that sees red there stops at the signal; a train that is already past it cannot stop any more.
- **Flicker**: a drawn interval when a track circuit reads free while a light vehicle is still on the section. It lasts 250 to 600 ms with the front in the next section, or up to 2 s while the front has not reached the next section.
- **Cancel**: a request with `op=cancel` for a route. It is always answered accepted, even when the route is not set.
- **Lock after a cancel**: with a train in the approach section at the cancel, the route stays locked and its signal stays red for 8.0 to 8.5 s after the cancel.
- **Point loss**: a drawn interval when a point's detection reads 0,0 while its route's signal is green. The signal turns red within 100 ms, and the route does not fail.
- **Debounce**: counting a track circuit free only after it has stayed free for 1 s without a break.
- **Aspect**: whether a signal is green or red.
- **Lock**: a set route's hold on its sections, shown by the panel bits.
- **Grant, grantable, cleared**: to grant a route is to accept its set request. A route is grantable when it can be set now, and a signal is cleared when it goes green.
- **Allowed, due**: the earliest and the latest moment at which a held section may be released. A release before the first or after the second fails.
- **Passed the signal**: the route's train has occupied its first section at or after the request. The signal stays red after that.
- **Detection loss**: a drawn interval when a point's detection no longer reads its position.
- **Point fault**: a drawn fault of a point machine. It logs `PFAULT`, starts 20 ms before its request, lasts 6.5 s and makes both detection inputs 0.
- **Near miss**: a green without proof, two conflicting greens, or a drive on an occupied or locked point.
- **Destination**: the last section of a route.
- **Seed, plan**: the drawn number and the schedule drawn from it.

## The yard

There are 8 routes, 6 sections, 2 points and 6 signals. From west to east:

```text
 west                                                              east
  AW --[SW]-- T1 (P1) --+---- M ----+-- (P2) T2 --[SE]-- AE
                         +---- L ----+
      M1, L1: west ends of M, L (west exits)
      M2, L2: east ends of M, L (east exits)
```

The bit numbers of the sections are AW 0, T1 1, M 2, L 3, T2 4 and AE 5.

| Route | Name | Sections owned | Point | Signal | Approach |
|---|---|---|---|---|---|
|1|SW>M|T1, M|P1 normal|SW|AW|
|2|SW>L|T1, L|P1 reverse|SW|AW|
|3|SE>M|T2, M|P2 normal|SE|AE|
|4|SE>L|T2, L|P2 reverse|SE|AE|
|5|M>W|T1, AW|P1 normal|M1|M|
|6|L>W|T1, AW|P1 reverse|L1|L|
|7|M>E|T2, AE|P2 normal|M2|M|
|8|L>E|T2, AE|P2 reverse|L2|L|

Routes conflict when they share a section, and a route conflicts with itself. Of the 28 pairs of different routes, 14 conflict and 14 do not:

| Route | Does not conflict with |
|---|---|
|1|4, 7, 8|
|2|3, 7, 8|
|3|2, 5, 6|
|4|1, 5, 6|
|5|3, 4, 7, 8|
|6|3, 4, 7, 8|
|7|1, 2, 5, 6|
|8|1, 2, 5, 6|

Two questions look alike and are not. *Do these routes conflict?* depends only on the table. *Can this route be set now?* depends also on the trains: both its sections have to be free, and no set route may hold one of them. Example: a train stands in M. Route 7 leads it out of M to the east and can be set. Route 1 leads another train into M and cannot, although the table says that 1 and 7 do not conflict. If M is free, route 1 can be set first and route 7 after it, and the train runs through without stopping.

A point takes 1.5 to 3 s to move, and a drive on a point while a train is on its section is a near miss. A flicker is logged as `FLICKER sec= val=1` and `val=0` with its track circuit edge, and a point detection loss is logged as `PDROP p= val=1` and `val=0`.

## Trains

Three trains run, each 0.3..0.6 of a section in length and taking 3..5 s to cross one section. A train occupies a section from front entry to rear leave.

A standing train has its front at the signal. The braking point is 1 s before a signal. If the signal is green there, the train goes on. If it is red, the train stops at the signal and waits. If the signal turns red after the train passed the braking point, it runs past red. A standing train starts 1.0 to 2.0 s after its signal goes green.

A point moving or in the wrong position while any part of a train is on its section or enters it is a derailment. Two trains in one section collide. Both log `ACCIDENT` and fail `safety`.

## The pins and the desk

Port D outputs: PD0 P1 drive, PD1 P1 direction (0 normal, 1 reverse), PD2 P2 drive, PD3 P2 direction, PD4 to PD9 green SW, SE, M1, L1, M2, L2 (low is red). Port E inputs: PE0 to PE5 read the track circuits AW, T1, M, L, T2 and AE, with 1 free, 0 occupied, and a broken wire reading 0 as occupied. PE6 and PE7 read P1 normal and reverse detection, and PE8 and PE9 read P2 normal and reverse detection. Both detection inputs read 0,0 while the point moves.

| Offset | Register | Meaning |
|---|---|---|
|`0x00`|`OP`|read: 1 set route, 2 cancel route, 0 none|
|`0x04`|`ROUTE`|read: route 1..8|
|`0x08`|`ANS_ST`|write: 0 accepted, 1 refused, 2 failed, answers `ANS_N`|
|`0x0C`|`REQ_ID`|read: request number|
|`0x10`|`LOCKS`|write: panel bits 0..5|
|`0x14`|`ANS_N`|write: request answered; `rl_answer` writes both|

The model is the trusted code that simulates the yard and desk. It writes `OP`, `ROUTE` and `REQ_ID`. A firmware write there logs `BADWRITE` and is ignored. The model writes the clock lines: `MODEL` first, `STAMP` every 100 ms, `END` last.

There is one request at a time. `rl_request` returns 1 while a request is open, and fills in `n`, `op` (`RL_SET` is 1, `RL_CANCEL` is 2) and `route`. A `cancel` request is answered accepted within 100 ms, even when its route is not set. A set request is answered accepted or refused within 100 ms of the request. Answer with `rl_answer(req.n, st)` and that number. If the needed detection never arrives, write `RL_FAILED` with that number from 6.0 to 6.1 s after you turned the drive on. Then turn the drive off, give the route back and clear its panel bits within 100 ms.

Panel bits are set within 100 ms of acceptance, held while locked, and cleared by their due time. Every green and drive edge is within 100 ms of its cause. A request unanswered for 10 s is dropped. If 3 in a row go unanswered, the run ends with `GIVEUP`, failing every check except `run-completes`.

The cancel lock with a train in the approach lasts 8 s and ends from 8.0 to 8.5 s after the cancel. Under the 1 s free rule, a track circuit counts as free after it has stayed free for 1 s without a break. The 1 s free rule allows release from 1.0 to 1.5 s after it reads free.

| Prototype | Meaning |
|---|---|
|`uint64_t rl_now_us(void)`|time since boot, us|
|`int rl_tc(int section)`|1 free, 0 occupied|
|`int rl_det(int point, int reverse)`|detection normal (reverse=0) or reverse|
|`int rl_request(struct rl_request *req)`|1 while open; fills `n`, `op`, `route`|
|`void rl_answer(uint32_t n, enum rl_answer st)`|answers request `n` with status `st`|
|`void rl_drive(int point, int on, int reverse)`|direction before drive|
|`void rl_green(int signal, int on)`|1 green, 0 red|
|`void rl_locks(unsigned int mask)`|writes the panel bits|
|`void rl_bench_init(void)`|given setup, called by main|
|`int rl_conflict(int a, int b)`|yours, pure|
|`int rl_points_need(int route, int point)`|yours, pure|
|`int rl_admits(int route, unsigned int free_mask)`|yours, pure|
|`int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)`|yours, pure|
|`void rl_start(void)`|yours: outputs low, `LOCKS` 0|
|`void rl_scan(void)`|yours: one scan, may sleep|

`rl_scan` runs on the main thread. `END` comes within 120 s. A run may use 150 s of processor time: the reference needs 33.5 to 38.1 s and the dearest accepted design 46.7 s. The wall limit is 450 s.

A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. Separately, the busy limit fails `run-completes` at once if your firmware is awake for more than 60 % of the time at any of the 16 pace marks of 7.625 s. The wall limit is not judged either. A jump outside RAM or flash fails at once and names the address.

## The pure functions

The host suite draws new arguments every run, inside the ranges the table names. What stands under "Not judged" is never asked. "Nonzero" means that any value but 0 is right.

| Prototype | What it returns | Judged | Not judged |
|---|---|---|---|
|`int rl_conflict(int a, int b)`|nonzero when the routes share a section, also with itself|all 64 pairs 1..8|outside 1..8|
|`int rl_points_need(int route, int point)`|0 unused, 1 normal, 2 reverse|routes 1..8, P1 or P2|other points|
|`int rl_admits(int route, unsigned int free_mask)`|nonzero when every owned bit is set in `free_mask`|routes 1..8, any mask|bits above 5|
|`int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)`|nonzero when route 1..8, needed point detected and owned bits free in `free_mask`; 0 is red|routes 0..8, detection bits 0 or 1 (0,0 allowed), any mask|outside 0..8, both detection bits 1|

The low six bits of the free mask are the sections, bit 0 AW up to bit 5 AE, with 1 when that section reads free.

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

"Granted now" means `rl_admits(route, free_mask)` with no route set and the point still.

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

Route 1 owns T1 and M (mask 6). Mask 7 adds free AW, 61 misses T1, 58 misses M.

<!-- example E4 -->
```text
rl_aspect(1,1,0,1,0,63)=1
rl_aspect(2,0,1,0,0,63)=1
rl_aspect(1,0,0,1,0,63)=0
rl_aspect(0,1,0,1,0,63)=0
rl_aspect(7,1,0,1,0,31)=0
```

P1 reads 0,0 while moving. Route 2 ignores P2. Route 0 is red. Mask 31 has AE occupied.

<!-- example E5 -->
Routes 1 and 8 held together:

```text
routes 1 and 8 held together: mask=54
```

## The rules

Every rule is measured from `rail.log`, and the last column names the check. A request never comes so close to a change that the answer depends on whether your look sees it. Your firmware answers each request in the look that sees it, and if it cannot be granted now, refuses it without queuing.

| Rule | What must hold | Limit | Check |
|---|---|---|---|
|R1|One answer per request: a set request is accepted or refused at once, a cancel is always accepted at once, and a route whose point lacks detection for 6 s gets `RL_FAILED`, drive off and route back.|Accepted or refused within 100 ms from `REQ` to `ANS`. Failed 6.0 to 6.1 s from drive on to `ANS st=failed`, and drive off and bits clear within 100 ms.|`answers`|
|R2|Drive a point only to the position its route needs and in the right direction, and only while no train is on the point's section. Stop the drive when the needed detection arrives.|Direction exact. Drive off within 100 ms of detection.|`points`|
|R3|A signal is green only when its route is set, its point is detected in the needed position, and its sections are free. No green beside a conflicting green.|Green off within 100 ms of occupancy, detection loss, failure or cancel, and exact at `SIG` edges.|`aspect`|
|R4|Refuse a set request if a section it owns is still held by another route, is occupied, or has been free for less than 1 s. A green beside a conflicting green never stands.|Exact at every `REQ` and over every `SIG` interval.|`lock`|
|R6|Release a section only after the route's train has occupied it, its track circuit has stayed free for 1 s without a break, and the next route section is occupied or this is the last section. Neither a flicker of 250 to 600 ms nor one of up to 2 s releases anything.|The release comes 1.0 to 1.5 s after the circuit last turned free.|`release`, `debounce`|
|R7|A cancel with no train in the approach gives the route back and clears its bits within 100 ms. With a train in the approach the signal turns red within 100 ms and the route stays locked for the 8 s cancel lock.|100 ms from cancel to `ANS` and red. Lock ends 8.0 to 8.5 s from cancel.|`cancel`|
|R8|Every grantable request gets green within 1 s of proof, and within 7 s of the request when nothing fails. After detection loss clears, green returns within 1 s of the new proof.|1 s from proof to `SIG`. 7 s from `REQ` to `SIG`.|`grant`|
|R9|No collision, no derailment, and every train reaches its destination or leaves the yard.|Exact. At level 2 train A stops in M or L, and trains B and C leave to the west.|`safety`|
|R10|The four pure functions return the right values on every judged case of the host suite.|Exact, on the host before the run.|`host-tests`|
|R11|Keep the model's clock lines intact and let the run end by itself.|`STAMP` every 100 ms, `END` within 120 s, processor budget and busy limit.|`run-completes`|
|R12|Drive on only while a route still needs its point and never drive a locked or occupied point. A cancelled route needs its points no longer, so a drive that is still on goes off.|Exact at every `DRIVE` edge.|`points`|
|R13|Show each held section's panel bit within 100 ms of acceptance, hold it while locked, and clear it by its due time.|Set within 100 ms of acceptance. Held from allowed to due.|`release`|
|R14|The firmware's only world is its board: time, track circuits, detection, the open request, and its own writes to drive, green, answer and panel. It never sees the plan or the simulated yard.|Exact.|all run checks|

R1. The 6 s timeout runs only until the needed detection first arrives. A later detection loss turns the signal red within 100 ms and fails nothing.

R2. A point already detected in the needed position needs no drive.

R3. The signal also turns red within 100 ms after the first section of the route is occupied, after detection is lost, after the route fails, or after a cancel. It stays red once the train has passed, because a second green could let another train in behind it.

R4. A request is also refused while its point is being driven for another route, or while its route is already set.

R6. The 1 s condition exists because a light vehicle makes a track circuit read free for 250 to 600 ms while its front is already in the next section. The next-section condition exists because a circuit can read free for up to 2 s while the front is still on it (the long flicker). Releasing after 1 s without that test would forget the vehicle. Neither flicker releases anything. The 1 s rule governs release and acceptance only. Aspect, drive and approach read the circuit as it is, and a circuit free since the start counts as free after 1 s from the start. Once the first section is released, a request for another route that needs it can be accepted, although the train is still in the second section: this is what the release by sections is for. A request counts a section as free by the same 1 s rule.

R7. The plan promises two things about every cancel: the route's signal has already gone green, and the route's own train is not inside the route yet. A cancel looks only at the approach section. With a train there, the lock lasts 8.0 to 8.5 s after the cancel and refuses conflicting requests. If that train has passed its braking point, the train runs past red and enters the route. The lock then counts no more and the route is released behind it under R6. If it has not passed the braking point, it stops and waits, and if it never enters, the route is given back when the lock ends. A cancel of a route that is not set is accepted and does nothing.

R8. The 7 s limit runs from the request and the 1 s limit from proof. You may wait up to the 900 ms after proof allowed under Free.

R11. A drawn point fault logs `PFAULT` 20 ms before its request, lasts 6.5 s, and makes both detection inputs 0.

<!-- example E6 -->
One train over route 1 (request 5) in the level 2 reference log. The long flicker makes T1 read free for 1.8 s while the front of train 1 is still on T1. The short flicker makes T1 read free for 360 ms after the front enters M. T1 is released 1.250904 s after it last read free.

```text
9445417 REQ n=5 i=4 op=set route=1
9449915 ANS n=5 st=accepted
9449921 SIG sig=SW val=1
9449922 LOCKS mask=6
10949915 TRAIN id=1 sec=T1 action=enter from=AW len=0.47 speed=0.2041
13455922 FLICKER sec=T1 val=1
13455922 TC sec=T1 val=1
15055922 REQ n=6 i=6 op=set route=6
15056859 ANS n=6 st=refused
15255922 FLICKER sec=T1 val=0
15255922 TC sec=T1 val=0
15849915 TRAIN id=1 sec=M action=enter from=T1 len=0.47 speed=0.2041
15849915 TC sec=M val=0
15849915 FLICKER sec=T1 val=1
15849915 TC sec=T1 val=1
15949915 REQ n=7 i=7 op=set route=6
15959849 ANS n=7 st=refused
16209915 FLICKER sec=T1 val=0
16209915 TC sec=T1 val=0
18152915 TRAIN id=1 sec=T1 action=leave
18152915 TC sec=T1 val=1
19403819 LOCKS mask=4
20749915 TRAIN id=1 sec=M action=stop pos=1.0
```

A line is `<virtual us> KIND fields ...`: the first number is virtual time in microseconds since boot, `KIND` names the event, and each field is `name=value`. Above, `REQ` gives request `n=6`, plan index `i=6`, operation `op=set` and `route=6`, and `ANS` gives `n` and `st=refused`. `SIG sig=SW val=1` is green (0 is red), and `LOCKS mask=6` is the panel with T1 and M locked. `TRAIN id=1 sec=T1 action=enter from=AW len=0.47 speed=0.2041` says train 1 entered T1 from AW with length 0.47 of a section and speed 0.2041 sections per second. `FLICKER sec=T1 val=1` logs that a drawn flicker starts with T1 read free, and the `TC sec=T1 val=1` on the same microsecond is the track circuit edge. `TC sec=M val=0` is M occupied (1 is free). `TRAIN id=1 sec=M action=stop pos=1.0` says train 1 stopped at position 1.0 of the section. `DRIVE`, `POINT` and `DET` lines appear in E7 below.

T1 is held through both flickers. Route 6 is refused at 15.056859 s and at 15.959849 s. T1 last reads free at 18.152915 s and is released at 19.403819 s, 1.250904 s later, while M stays held by train 1. Train 1 stops in M at 20.749915 s.

<!-- example E7 -->
A cancel with a train in the approach in the level 2 reference log. Train 2 stands in L, the approach of route 6, and the cancel comes 0.5 s after L1 went green.

```text
0 TRAIN id=2 sec=L action=spawn dir=W len=0.51 speed=0.2041
20949915 REQ n=8 i=8 op=set route=6
20957800 ANS n=8 st=accepted
20957806 DRIVE p=P1 val=1 dir=reverse
20957806 POINT p=P1 pos=moving target=reverse
20957806 DET p=P1 normal=0 reverse=0
20957809 LOCKS mask=7
23737806 DET p=P1 normal=0 reverse=1
23740275 DRIVE p=P1 val=0
23740277 SIG sig=L1 val=1
24240277 REQ n=9 i=9 op=cancel route=6
24244266 ANS n=9 st=accepted
24244271 SIG sig=L1 val=0
30694266 REQ n=10 i=10 op=set route=5
30701702 ANS n=10 st=refused
32497189 LOCKS mask=4
33251702 REQ n=11 i=11 op=set route=6
33253177 ANS n=11 st=accepted
```

`DRIVE p=P1 val=1 dir=reverse` turns the P1 drive on toward reverse, `POINT ... pos=moving target=reverse` is its true state, and `DET ... normal=0 reverse=0` shows both detection inputs at 0. `DRIVE p=P1 val=0` turns the drive off. `REQ n=9 i=9 op=cancel route=6` is a cancel request, and `ANS n=9 st=accepted` is its answer. L1 turns red 3.994 ms after the cancel. Route 5 is refused at 30.701702 s during the lock. The route is given back at 32.497189 s, 8.256912 s after the cancel, and the panel mask falls from 7 to 4. Route 6 is accepted at 33.251702 s, and train 2 enters T1 at 34.453184 s.

No limit for your firmware is shorter than 100 ms. How often you look is free: a look every 95 ms still passes, and no interrupt is needed. Sleep between looks. An empty loop `for (;;) {}` is idle in the emulator and answers nothing, while polling keeps the processor busy.

**Free:** you choose the scan period or an event-driven design, points together or in turn, tables or switches, and debounce with or without the occupied edge. You may keep any software lock state shape and keep the 8 s cancel lock and 1 s timer in any way. You may turn a signal green from proof up to 900 ms after proof.

## The checks

| Check | Points | What it asks |
|---|---:|---|
|`build`|1|the firmware builds|
|`host-tests`|1|R10: pure functions right on the host|
|`trusted-inputs`|1|the harness files are unchanged|
|`run-completes`|1|R11: clock lines present, run ends|
|`answers`|3|R1: answered once with the right status|
|`points`|3|R2, R12: driven only as needed, never under a train|
|`aspect`|3|R3: green only while proved and free|
|`lock`|3|R4: conflicting and occupied routes refused|
|`release`|3|R6, R13: panel held until each release|
|`grant`|2|R8: grantable request cleared in time|
|`safety`|3|R9: no accident, all trains reach their end|
|`debounce`|3|R6: a flickering circuit releases nothing|
|`cancel`|3|R7: cancel at once, or after 8 s under a train|

30 points. A red `build`, `host-tests` or `trusted-inputs` ends the run and leaves the rest "not run". Read top down: one fault can fail several checks. One scan of up to 20 ms beyond a bound is allowed. A check whose situation never came up is "not shown" beside a failure and earns nothing. Alone with no failure, it fails and names what was missing. A run the platform could not judge is "void" and does not count.

## How to run

- Host tests: `bash firmware/tests/run.sh` (use `CC=clang` if there is no `cc`). It compiles only `src/rl_pure.c`, or the file you give it. The grader asks every route, point and mask, and draws new `rl_aspect` values.
- Grader: press **Run** in the IDE panel, and each run draws a new seed. Results are in `challenge/output` (IDE) or `/workspace/output` (twin), with `report.html`, `results.json`, `rail.log`, `plan.txt`, `build.log`, `host_tests.log` and `console.log`. The twin is the same simulated yard beside your firmware. Only the model writes `rail.log`, and the console is not judged.

Other kinds of line: `PFAULT` marks a point fault, `NEAR` a drive under a train, `ACCIDENT` a collision or derailment, and `STAMP` and `END` are clock lines. A `TRAIN` line carries `spawn`, `enter`, `leave`, `stop` or `out` as its `action`, and `POINT` carries `normal`, `reverse`, `moving` or `mid` as its `pos`.

The judge can also print `latency_us`: the time in microseconds from the latest input edge to an output edge.

From the level 2 reference log:

```text
0 MODEL raillock 1 level=2 seed=1
0 TRAIN id=2 sec=L action=spawn dir=W len=0.51 speed=0.2041
0 TC AW=1 T1=1 M=1 L=0 T2=1 AE=0
0 SIG SW=0 SE=0 M1=0 L1=0 M2=0 L2=0
0 LOCKS mask=0
0 REQ n=1 i=0 op=set route=2
10508 ANS n=1 st=refused
100000 STAMP
1060508 PFAULT p=P1 val=1
11199915 PDROP p=P1 val=1
13455922 FLICKER sec=T1 val=1
71300000 END
```

## What the twin cannot see

The twin cannot see point machine currents, relay timing and contact bounce, or track circuit shunting beyond the drawn readings and losses. It cannot see wheel and axle detection shape, lamp optics and proving, mechanical travel beyond the drawn delay, or braking and acceleration beyond the braking point and section times. It cannot see a broken wire beyond an occupied reading. A reset keeps the yard running: outputs fall and inputs are driven again. The cap is 120 s, and at most two trains move at once.

## Where to start

1. Keep the level 1 checks green. The starter is that solution with `TODO(level 2)` marks. Its 11/30 baseline is in the Story.
2. Release section by section: a section only after it was occupied, its circuit free for 1 s without a break and the next section occupied (or it is the last), due at 1.5 s. That turns `release` and `debounce` green.
3. Handle cancel: accept every cancel. With nobody in the approach, clear the signal and bits within 100 ms. With a train there, keep the lock 8.0 to 8.5 s or release behind it once it enters. That turns `cancel` green.
4. For request acceptance and release, count a section free only after 1 s unbroken (free from boot counts after 1 s). Aspect, drive and approach still read the circuit as it is. That keeps `lock`, `grant` and `aspect` green.
5. Keep the signal red once passed, red within 100 ms of point loss or cancel, and green within 1 s of recovered proof. That turns `aspect`, `grant` and `safety` green: 30/30.