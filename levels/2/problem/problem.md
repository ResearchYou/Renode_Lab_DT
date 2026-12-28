# TurnKeeper, level 2: keep the bus alive

You have solved level 1, or you are given a solution of it: the two files you start from are
correct for level 1. Now the bus misbehaves. Tokens get lost, the station you pass yours to dies,
new masters appear, some values take 300 ms to read, and in the end you are the only one left.

**This statement is the standard**, as at level 1: the rules are in the style of MS/TP, the lab
grades these rules, and the frame format, the application, the interface, `bus.log`, the known
differences from MS/TP and the requirements R1 to R9 are those of level 1 (they are repeated in
short below). Every requirement of level 1 still counts.

## What you write

`src/tk_frame.c` and `src/turnkeeper.c`. Two new pure functions, which the given solution lacks:

| Function | Meaning | Examples |
|---|---|---|
| `tk_next_address(a, self)` | the address after `a`, round 0..15, never `self` | (self 3) 4 -> 5; 15 -> 0; 2 -> 4 |
| `tk_slot_us(self)` | the silence after which station `self` may make a new token | 2 -> 520000; 3 -> 530000; 4 -> 540000 |

Check them without the simulation: `bash tests/run.sh`.

## What the level 1 solution does here

With only the two functions written, the given solution passes most level 1 checks and fails the
eight new ones. It also fails `turn` on every run, `ignores` on about half and `one-frame` on a few: a
slow point is read for about 300 ms where the bus is served, so its data goes out long after the
request, when the token is elsewhere or just as if it were the answer to whatever came since. That is
no flaw of level 1, which never asks for a slow point.

## Requirements

R1 to R9 as at level 1: `frame-check`, `turn`, `token`, `one-frame`, `poll-answer`, `reply`,
`outbox`, `ignores`, `frame-gap`. New:

| # | Requirement | Limit | Where the number comes from | Check |
|---|---|---|---|---|
| R10 | If the bus is silent, make the token at 500 ms + 10 ms x your address | your first byte from 4 ms before to 6 ms after that instant | MS/TP's no-token time and slot time | `lost-token` |
| R11 | If the successor does not start within 25 to 30 ms of your token, send the token once more, and only once | each wait from 18 to 42 ms | MS/TP's usage timeout | `retry` |
| R12 | Then poll upwards from the silent station, address by address (15 is followed by 0, never your own), one each 25 to 30 ms; the first station that answers is your successor | each wait from 18 to 42 ms, the order exact | MS/TP's successor search | `search` |
| R13 | Every 50 tokens, or oftener but not oftener than every 25, poll one address between you and your successor; a master that answers gets your token | 16 to 70 tokens of yours between polls; a new master has your token within 300 tokens of yours | MS/TP polls every 50 tokens | `new-master`, `poll-rate` |
| R14 | A request for a slow point (`0x80..0xFF`): answer Reply Postponed | 250 ms | MS/TP's reply delay | `postponed` |
| R15 | Its data then goes with a token, when it is ready, with a value read after the request | at most 4 tokens of yours pass while it is ready | this lab's count | `deferred` |
| R16 | Alone on the bus, keep sending your reports and poll one address at least every 300 ms; a new master gets the token | a report goes out within 600 ms; a new master has your token within 7 s | this lab's own rule | `sole` |
| R17 | Your node waits without keeping the processor busy: it is idle for at least half of the run | the instructions executed are at most half of those a processor that is never idle executes in the time simulated | this lab's limit: a node that waits in blocking calls or sleeps uses a few percent, a loop that never sleeps 100 % | `idle` |

R14 cannot be met if the thread that serves the bus does the slow read. Several requests for slow
points can be waiting at once. `tk_point_read` may be called from any thread; each call makes its
caller sleep.

## The run

26 virtual seconds, the times drawn anew for every evaluation. First the things of level 1, with fast
and slow requests. Then, in order: your successor dies; a new master joins between you and your new
successor; a station takes the token and dies (the token is lost); two requests for slow points arrive
together from one station; a second token is lost; every other station dies after it last hands
you the token; and while you are alone a new master appears at any address. Reports queue up
throughout.

In `bus.log`, new kinds of `EV` lines: `die <station>`, `lost <station>` (it took the token and
died), `join <station>`, `killall`, `regen <station>` (another station had to make the token: you
did not).

## The checks, and which to read first

One missing piece fails many checks at once: without answering polls for new masters or searching a
successor, the ring stands still. Read them in this order and fix the first one that fails:

1. `build`
2. `host-tests`
3. `trusted-inputs`
4. `run-completes`
5. `idle` (R17): the processor is idle for at least half of the run.
6. `frame-check` (R1)
7. `retry` (R11)
8. `search` (R12)
9. `new-master` (R13)
10. `lost-token` (R10)
11. `postponed` (R14)
12. `deferred` (R15)
13. `sole` (R16)
14. `poll-rate` (R13)
15. `ignores` (R8)
16. `turn` (R2)
17. `token` (R3)
18. `poll-answer` (R5)
19. `reply` (R6)
20. `outbox` (R7)
21. `one-frame` (R4)
22. `frame-gap` (R9)

A red host suite ends the evaluation before the simulation. Every reason names the event and its
time: look for that time in `bus.log`.

**Processor budget.** A run that uses more than 60 processor seconds of the emulator is stopped; a
node that waits properly uses well under half of that. A sleep before each frame adds up over a
turn.

**Waiting (R17).** The bench counts the instructions the processor executes (the `LOAD` lines of
`bus.log`); a sleeping processor executes none. `idle` compares their number between the first and
the last `STAMP` with what a never-idle processor executes in that time. Wait in a blocking call or
a sleep: `tk_bus_get` with `K_NO_WAIT` is allowed only in a thread that also sleeps.

## What this twin cannot see

As at level 1: a UART byte you send takes no time (a 21-byte frame is handed over in about 5 us), so
collisions, byte times, the turnaround delay, the gaps between your bytes and the driver enable are
not graded; on a real board they would matter. The other stations' bytes take 260 us each. Noise
below a byte does not exist. A slow sensor read takes about 300.5 ms.
