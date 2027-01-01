# TurnKeeper, level 2: keep the bus alive

You have solved level 1, or you are given a solution of it: the two files you start from are
correct for level 1. Now the bus misbehaves. Tokens get lost, the station you pass yours to dies,
new masters appear, and in the end you are the only one left.

**This statement is the standard**, as at level 1: the rules are in the style of MS/TP, the lab
grades these rules, and the frame format, the application, the interface, `bus.log`, the known
differences from MS/TP and the requirements R1 to R9, R14 and R15 are those of level 1 (they are
repeated in short below). The terms MS/TP, BACnet, CRC and reflected polynomial, and the example
loop of a reflected CRC, are in level 1's statement. Every requirement of level 1 still counts.

## What you write

`src/tk_frame.c` and `src/turnkeeper.c`. Two new pure functions, which the given solution lacks:

| Function | Meaning | Examples |
|---|---|---|
| `tk_next_address(a, self)` | the address after `a`, round 0..15, never `self` | (self 3) 4 -> 5; 15 -> 0; 2 -> 4 |
| `tk_slot_us(self)` | the silence after which station `self` may make a new token | 2 -> 520000; 3 -> 530000; 4 -> 540000 |

Check them without the simulation: `bash tests/run.sh`.

## What the level 1 solution does here

With only the two functions written, the given solution fails the six new checks: `lost-token`,
`retry`, `search`, `new-master`, `poll-rate` and `sole`. It already answers requests for slow points
as R14 and R15 ask: Reply Postponed at once, the value later while it holds the token.

## Requirements

R1 to R9 as at level 1: `frame-check`, `turn`, `token`, `one-frame`, `poll-answer`, `reply`,
`outbox`, `ignores`, `frame-gap`; R14 and R15 as at level 1: `postponed`, `deferred` (at most 6
tokens of yours pass while a report is queued or a slow answer is ready). New:

| # | Requirement | Limit | Where the number comes from | Check |
|---|---|---|---|---|
| R10 | If the bus is silent, make the token at 500 ms + 10 ms x your address | your first byte from 4 ms before to 6 ms after that instant | MS/TP's no-token time and slot time | `lost-token` |
| R11 | If the successor does not start within 25 to 30 ms of your token, send the token once more to it, and only once; if it stays silent for a second 25 to 30 ms, start the search | each wait from 18 to 42 ms, and two tokens at most | MS/TP's usage timeout | `retry` |
| R12 | Then poll upwards from the silent station: the first poll goes to the address after the silent station, then each next address (15 is followed by 0, never your own), one each 25 to 30 ms; stop at the first station that answers, which is your successor. Asking all 15 other addresses with no answer, the last being the silent station itself, means you are alone | each wait from 18 to 42 ms, the order exact, 15 polls at most before you are alone | MS/TP's successor search | `search` |
| R13 | Every 50 tokens, or oftener but not oftener than every 25, poll one address between you and your successor; a master that answers gets your token | 16 to 70 tokens of yours between polls; a new master has your token within 300 tokens of yours | MS/TP polls every 50 tokens | `new-master`, `poll-rate` |
| R16 | Alone on the bus, keep the token: send no token frame to anybody. Keep sending your reports and poll one address at least every 300 ms; a new master that answers gets the token | a report goes out within 600 ms; a new master has your token within 7 s | this lab's own rule | `sole` |
| R17 | Your node waits without keeping the processor busy: it is idle for at least half of the run | the instructions executed are at most half of those a processor that is never idle executes in the time simulated | this lab's limit: a node that waits in blocking calls or sleeps uses a few percent, a loop that never sleeps 100 % | `idle` |

In the tables, the time a rule gives is what to aim at; the time window in its limit column is what
the check accepts.

Example: your address is 3 and your silent successor is 5. The second token to 5 is unanswered, so
the search polls 6, 7, ..., 15, 0, 1, 2, 4, 5: the first address after 5, then upwards without 3,
with 5 itself last. That is 15 polls; if none is answered, you are alone.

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
11. `sole` (R16)
12. `poll-rate` (R13)
13. `ignores` (R8)
14. `turn` (R2)
15. `token` (R3)
16. `poll-answer` (R5)
17. `reply` (R6)
18. `postponed` (R14)
19. `deferred` (R15)
20. `outbox` (R7)
21. `one-frame` (R4)
22. `frame-gap` (R9)

A red host suite ends the evaluation before the simulation. Every reason names the event and its
time: look for that time in `bus.log`.

**Stopping a run.** A run is stopped and fails when your processor has been busy more than 90 %
of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between
events stays far below that: the reference is busy about 2 % of the time. A run also ends at
once, and fails, when your code jumps to an address where the chip has neither RAM nor flash;
the report names the address. A run may use 150 s of processor time of the emulator (the
reference has needed up to 26.0 s). A run stopped at this limit fails when your firmware used
it up: no look was reached (some loops that never sleep slow the emulation that much), your
processor was found busy for more than half of the time (R17), or the run got stuck later in a
loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading
machine was probably busy, so run it again. R17 still grades the whole run, by the
instructions your processor executed; these limits only end a run early.

**Waiting (R17).** The bench counts the instructions the processor executes (the `LOAD` lines of
`bus.log`); a sleeping processor executes none. `idle` compares their number between the first and
the last `STAMP` with what a never-idle processor executes in that time. Wait in a blocking call or
a sleep: `tk_bus_get` with `K_NO_WAIT` is allowed only in a thread that also sleeps.

## What this twin cannot see

As at level 1: a UART byte you send takes no time (a 21-byte frame is handed over in about 5 us), so
collisions, byte times, the turnaround delay, the gaps between your bytes and the driver enable are
not graded; on a real board they would matter. The other stations' bytes take 260 us each. Noise
below a byte does not exist. A slow sensor read takes about 300.5 ms.
