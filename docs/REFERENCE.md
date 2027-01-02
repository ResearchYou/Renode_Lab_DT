# StreamGate references and starters (build step 3)

| Tree | What it is |
|---|---|
| [reference/firmware-l1/src](../reference/firmware-l1/src) | level 1 reference |
| [reference/firmware-l2/src](../reference/firmware-l2/src) | level 2 reference: level 1's pure files byte for byte; `server.c` adds the LOST count and frame and the silent timer |
| [firmware/src](../firmware/src) | level 1 starter: stubs, with comments that name what is missing |
| [levels/2/firmware/src](../levels/2/firmware/src) | level 2 starter: the pure functions of the reference and a simpler server that is right at level 1. It sends each record at once and waits until the client's TCP has taken it |

## Design

- One thread, one loop: `zsock_poll` with 10 ms, then all datagrams, one accept, all clients' frames, all queues.
  Every send and receive is `ZSOCK_MSG_DONTWAIT`.
- A client keeps the frame in flight and how much of it went; a queue of 16 drops its oldest waiting record.
- One repeat filter for the server. `subscribed` says that a HELLO has come.
- Level 2: a count of dropped records goes out as LOST before the next DATA; a client without a whole frame for
  3.5 s is closed. A fifth connection finds no slot and is closed, at both levels.

## Why level 2 starts from a simpler server

Level 2 is the slow client. The level 1 reference already queues and sends in parts without waiting, so from it level 2 would
be 30 typed lines and the lesson would be given away. The starter waits in `zsock_send` instead, as most first servers do.
It passes level 1 at 10 of 10 seeds (`sg08r-1`, graded 20/20 at seed 1). At level 2 one client that does not read stops
it for 10 s: the healthy clients miss two thirds of their records, and seven checks fail at each of five seeds.

## Numbers

Typed lines ([typed_lines.py](../tests/typed_lines.py), limit 250): level 1 231 (`sg_pure.c` 68, `server.c` 163),
level 2 66 (`server.c`).

Runs (kit 1.17.0): `sg08-p1` (seed 1, references and starters), `sg08-p2` (seeds 1..40 of both references): 40 of 40
pass at each level. No warning in the three files in any of the four builds of `sg08-p1` (`-Wextra`). `sg08-p3`: one graded run each, below.

Graded at seed 1 (`sg08-p6`): references 20/20 and 32/32; level 1 starter 2/20 (host suite, 730 of 915 cases, nothing
flown); level 2 starter 12/32 (`framing`, `complete`, `reconnect`, `loss-report`, `catch-up`, `silent`, `full`; `sg08r-1`).
Rows that try to void their own run (level 1, none ended void): late network exit 1 (`run-completes`: first answer at
2.301 s); paced flood (915 frames in 100 ms) 20/20; raw frames 1 and 2 20/20; raw frame 3 exit 1 (`run-completes`:
Renode's `PacketConstraintException` on the TCP header); raw frame 4 20/20, Renode's Ethernet model drops the 14 bytes.

| A level (40 runs of `sg08-p2`) | wall s | processor s | peak MiB |
|---|---|---|---|
| 1: least, middle, most | 14.2, 14.4, 14.7 | 14.1, 14.3, 14.6 | 598, 611, 655 |
| 2: least, middle, most | 18.8, 20.3, 22.6 | 18.7, 20.3, 22.6 | 603, 614, 663 |

Margins at the worst of the 40 runs ([flown_margins.py](../tests/flown_margins.py)); limits are the judged ones:

| Quantity | Limit | L1 | L2 |
|---|---:|---:|---:|
| latency sensor frame to DATA on the switch | 60 ms | 99.8 % | 98.7 % |
| catch-up: first DATA after LOST (15 records old) | 68 | - | 77.9 % |
| catch-up: newest 16 missing (at most 1) | 4 | - | 75.0 % |
| catch-up: live latency | 60 ms | - | 99.7 % |
| silent close (3.500..3.509 s) | 2.995..4.060 s | - | 16.8 %, 13.6 % |
| fifth client closed | 500 ms | - | 99.9 % |
| virtual time | 25 s, 45 s | 61.6 % | 64.7 % |
| connections served (16; 12) | at least 10 | 60.0 % | 20.0 % |

The silent window cannot give 25 % at both ends (at best 14.3 %, SPEC "Margins"). The served count is exact: the plan
has 12 served connections at level 2. Optional records share of a connection: mean 22.6 % and most 42.9 % at level 1,
2.0 % and 5.8 % at level 2.

[`tests/test_reference.py`](../tests/test_reference.py) holds the clean sources, what the level 2 starter must not have, the line limit and the pure functions (sample suite and 20 draws of the grader's suite).
