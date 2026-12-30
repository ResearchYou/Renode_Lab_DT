# MeterLink: a smart meter's service port (design spec)

Branch `dev/meterlink-spec`; scenario branch when built `meterlink/scenario` (working name); task
lk01, candidate C4 of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec. One STM32F4
machine, one trusted C# model on its UART (`ReaderPeer.cs`, written in build step 1). Host model
[`link.py`](link.py), tests [`test_link.py`](test_link.py). Numbers are from
`python link.py --runs 1000 --jobs 2` (seeds 1..1000) and `--first 50001`. No model, harness or
reference of the scenario has flown: every verdict below is the host model's.

The design is fixed by the task brief's D1 to D9. What was bent is listed at the end.

## 1. Story, goals, what the student writes

**This statement is the standard.** The rules are *in the style of* HDLC as metering ports use it;
every rule and number is named here and the lab grades these rules. No standard's text was
available, and the scenario claims conformance to none. Among the differences a reader of HDLC will
see: one address byte for both directions, no header check, no P/F bit, no reject frame, no
segmentation bit (the message carries its own length), control values of its own for some frames.

A three-phase electricity meter (one STM32F4 Discovery, Zephyr 4.4.1) has a service port. An
inspector's handheld reader connects, asks for registers by number and reads them; some registers
are a few bytes, the load profile is some hundred. The reader has a small buffer: it says how large
a frame may be and how many may be on the way, and sometimes "not ready". The cable is bad: frames
get lost. The inspector walks away without saying goodbye.

Learning goals:
1. framing on a byte stream: flags, byte stuffing, a 16-bit check, recovery after damage;
2. a connection: connect, disconnect, refusal, sequence numbers modulo 8;
3. cutting a long message into frames and putting one together;
4. a sliding window and flow control;
5. retransmission by timeout, and why an acknowledgement is cumulative;
6. giving a connection up.

**Level 1, "frames and answers":** the codec (pure, host suite), connect and disconnect, refuse
without a connection, reassemble a request, answer a read in one frame, ignore damaged and foreign
frames. **Level 2, "the window":** long answers in frames, the window, not ready, retransmission,
repeated requests, the inactivity time-out.

The harness owns `main.c`, the UART glue with its receive interrupt, the register table, `include/`
and `prj.conf`. The student writes `src/ml_frame.c` (pure) and `src/meterlink.c` (`ml_run`). A red
host suite ends the run before Renode.

**Typed lines**, counted from a C sketch of the reference written for the count (non-blank; it
passes `cc -std=c11 -Wall -Wextra -c`, never run, not committed: relay,
`~/lab-scratch/lk01/sketch/`). 20 % is added, as StackWatch did; the last estimates came out
16 % low to 50 % high (TurnKeeper's section 1).

| File | L1 (from the starter) | L2 adds |
|---|---:|---:|
| `src/ml_frame.c` | 84 | 10 |
| `src/meterlink.c` | about 100 | about 80 |
| counted | **about 185** | **about 90** |
| +20 % | **about 220** | **about 110** |

Both are under 250. The split of `meterlink.c` between the levels was marked by hand, not measured
from two starters; step 3 counts it. Level 1 is large: if it is over 250 in step 3 the starter gives
`ml_fcs` and the stuffing helper (about 30 lines).

**What the twin cannot see** (drafted for the statement): "On this emulator a byte you send takes no
time. So bit time and baud rate, the gap between your bytes and the turn-around of a half-duplex
optical head are not graded and you need none of them here; on a real port you would. The lab's time
limits are on the simulated time between bytes it has logged."

## 2. Topology and the model

```
  STM32F4 (given main.c, receive ISR, register        USART2          ReaderPeer.cs
           access; student ml_frame.c, meterlink.c)  <---------->     the handheld reader,
  register values: model registers                                    reader.log
  console: not graded
```

- One machine: contract rule 12 does not apply. Rule 13: no GPIO interrupt input.

**The reader** plays a plan drawn from `ML_SEED`; the firmware never sees the seed. It is
`link.Sim`, and `ReaderPeer.cs` behaves the same:

- **Steps.** A plan is a list of steps (connect, read, noise, dup, disconnect, probe). A step starts
  its drawn `gap` after the one before it is done, or after that one's `limit`. Done: connect and
  disconnect when accepted, probe when refused, a read when the message is whole and the reader has
  acknowledged it; noise and dup at their limit. So the reader is never silent longer than a gap
  except where the plan says so. The plan's end is fixed: 200 ms plus the sum of all gaps and
  limits, cut down to a whole 100 ms, and three stamps (300 ms) added.
- **Acknowledging.** It holds an acknowledgement for a drawn 40..60 ms after the first information
  frame not yet acknowledged, then sends one `ready` with its receive number. It takes information
  frames in order only and drops others.
- **Faults of a read.** `lose_i = k` (counted from 0): the k-th information frame that arrives in this step
  (retransmissions count) is treated as never received. `lose_ack = n` (from 0): the n-th acknowledgement is
  not sent. `rnr = n` (from 1): from the n-th acknowledgement, if the message is not whole, it sends `not
  ready` instead and `ready` 0.5..0.9 s later. `mute`: at its first acknowledgement it stops
  sending anything for the rest of the step (3.1..3.5 s).
- **A request in two frames:** the second part goes 30 ms after the meter acknowledged the first,
  or after 200 ms without that.
- **Noise:** a read request with a wrong check, the same for another address, or cut after 2..6
  body bytes with no closing flag. It expects nothing.
- **Dup:** the reader repeats its last request frame, byte for byte.
- Register values are a function of the seed, the register and the reader's request number; the
  model sets them when it sends the request.
  The register table answers any register at any time. A register no request names answers four
  zero bytes on the twin (the model's `Sim` returns `value(seed, reg, 0, 4)`); no check reads such
  an answer. An extra ask fails no check, except a `READ` during a `dup` step, which fails `once`
  (measured in `lk03`, M7).

**Log** (`reader.log`, every line starts with the virtual time in us): `TX <hex>` a reader byte,
`RX <hex>` a firmware byte, `EV step <i> <kind>` at each step, `EV dropped` directly after the last
byte of the frame it drops, `EV lostack`, `EV busy`, `EV mute`, `READ <reg> <n> <len>` when the
firmware asks the register table, `STAMP` every 100 ms by the model's own clock (the line
`labkit.completion` reads), `END`.

## 3. Interface and requirements

Build: the harness's `prj.conf` sets a 2000 Hz fixed tick (`CONFIG_TICKLESS_KERNEL=n`).

**A frame:** `7E`, then address, control, information (0..64 bytes), check low byte, check high
byte, then `7E`. Between the flags `7E` is sent as `7D 5E` and `7D` as `7D 5D`. One flag may end a
frame and start the next; flags in a row are nothing. A frame shorter than 4 bytes, longer than 68,
with a wrong check or ending in `7D` is ignored without any answer.

**Check:** CRC-16/X-25: polynomial `0x1021` taken reflected (`0x8408`), start `0xFFFF`, reflected
in and out, final XOR `0xFFFF`, over address to the end of the information. Check value of
`123456789`: **`0x906E`** (tested).

**Control byte** (`R` = receive number, `S` = send number, both modulo 8):

| Frame | Control | From |
|---|---|---|
| connect (information: window 1..4, largest information field) | `93` | reader |
| disconnect | `53` | reader |
| accepted (information: connect's two bytes; empty for disconnect) | `73` | meter |
| refused (there is no connection) | `1F` | meter |
| ready | `R R R 0 0 0 0 1` | either |
| not ready | `R R R 0 0 1 0 1` | reader |
| information | `R R R 0 S S S 0` | either |

**Messages** (in information frames): `op, ...`. Read request: `01 02 reg_hi reg_lo` (op, length,
body). Answer: `81 reg_hi reg_lo len_hi len_lo` and then `len` bytes. A message may come in several
frames; its own length says where it ends.

**Why a time-out and no reject frame.** A lost acknowledgement and a lost last frame can be
repaired by a time-out only. One mechanism covers every loss; a reject frame would be a second one,
with its own lost-frame case. The cost is that a loss in the middle takes 200 ms to repair.

| # | L | Requirement | Limit (validator) | Source |
|---|---|---|---|---|
| R1 | 1 | Every frame you send is well formed and has your address | exact | D2 |
| R2 | 1 | Connect: answer `accepted` with its two bytes, and start both numbers at 0. Disconnect: `accepted` | 100 ms | D2 |
| R3 | 1 | Without a connection, an information or ready frame is answered `refused` | 100 ms | D2 |
| R4 | 1 | A request is answered with the register's value read after the request | 100 ms | D3 |
| R5 | 1 | A frame that is part of a request is acknowledged (`ready`); the request is answered when whole | 100 ms | D3 |
| R6 | 1 | Your frames carry `R` = the number of reader frames taken in order, `S` counting your information frames from 0 | exact | D2 |
| R7 | 1 | Damaged, cut and foreign frames draw nothing and cost nothing: the next frame is taken | exact | D3 |
| R8 | 2 | No information field is longer than the connect announced (use at least 16, or all that is left) | exact (the 16 is not judged) | D3 |
| R9 | 2 | Never more than `window` frames unacknowledged | count | D2 |
| R10 | 2 | While the window is open and more is to be sent, send at once: after a request or an acknowledgement the window is full or the message all sent | 25 ms | D5 |
| R11 | 2 | After `not ready` send no information until `ready` | exact | D2 |
| R12 | 2 | On that `ready`, send again at once everything from its `R`, then go on | 100 ms | D2 |
| R13 | 2 | Frames unacknowledged for 200 ms (timer restarted when you send one and when an acknowledgement moves forward; stopped while the reader is not ready): send all of them again, in order, from the oldest; here and in R12 the last of them follows within 25 ms of the first, so they may be paced | [150, 350] ms; 25 ms | D2 |
| R14 | 1/2 | A request frame received again is not answered again (answer `ready`, not judged) | exact | D4 |
| R15 | 1/2 | 2 s without a good frame for you: the connection is over. Send nothing more; refuse until a new connect | silent by 2.8 s | D2 |

**Where the designs next to each timed limit land** (host model; "reference" is `link.Node`)

| Limit | Accepted, nearest | Rejected, nearest | Note |
|---|---|---|---|
| answer, 100 ms | answers 15 ms late: 85 % under | a main loop that sleeps 200 ms: 100 % over | reference 16 us |
| window filled, 25 ms | one frame each 5 ms: 15.0 ms (40 % under) | one frame each 10 ms: 30 ms (20 % over, 10 ticks; by arithmetic, not a row); wait for each acknowledgement: 40 ms at least (60 % over) | a sender that leaves the window open |
| sent again, [150, 350] ms | 250 ms (29 % under 350); 200 ms: 33 % over 150 | 50 ms and 600 ms (mutants); by arithmetic 100 ms (33 % under) and 500 ms (43 % over) | |
| a repetition, 25 ms | one frame each 5 ms: 15.0 ms (40 % under) | only the oldest or only the newest frame (mutants); by arithmetic one frame each 10 ms: 30 ms (20 % over) | the judge asked for 5 ms until 30 Dec and refused a right design (`so02`) |
| after `ready`, 100 ms | 15 ms late: 85 % under | left to the 200 ms timer: 100 % over | |
| silence, 2.8 s | timer looked at each 100 ms: 2.0 s (29 % under) | never gives up | see below |
| short silence kept | 2 s against the longest drawn gap 1.4 s: 43 % over it | 0.5 s | |

A connection time-out of 1.5 to 2.7 s also passes: tolerated, not asked. One between 1.0 and 1.4 s
or between 2.8 and 3.5 s passes on some draws and fails on others: the statement says 2 s, and no
accepted alternative or mutant of the matrix may lie there.

**Free design choices (D7).** How bytes are taken (blocking with a time-out, or a poll of up to
10 ms); timers absolute or relative; an explicit `ready` before an answer or only the number in the
answer; one flag or several between frames; the size of information fields from 16 up to the
announced; sending the window at once or a frame every few milliseconds; a time-out from about
170 to 300 ms (the statement says 200); the idle timer as a timer or a periodic look.

## 4. Stimulus

`ML_SEED` draws; each level has its own draw. Address `0x10..0x6F`, another for the foreign frame,
8 register numbers (one with `7E` or `7D` in its low byte, so a request needs stuffing), short
registers 4..8 bytes, long 200..900 bytes, every value of 8 bytes or more holding a `7E` and a
`7D`. The connect's largest field: 32..64 at level 1, 32..48 at level 2. Acknowledgement delay
40..60 ms. Gaps between steps 100..200 ms.

| In every plan | L1 (end 7.4..8.1 s) | L2 (end 31.1..37.1 s) |
|---|---|---|
| connections (windows) | 2 (two of 1..4) | 3 (4, one of 1..2, one of 2..4, shuffled) |
| short reads / long reads | 8 / 0 | 8 / 5 (three of 600..900) |
| requests in two frames | 2 | 1 |
| damaged check / foreign / cut | 1 / 1 / 1 | 1 / 1 / 1 |
| a request without a connection | 1 (after a disconnect) | 1 (after the long silence) |
| lost information frame | 0 | 2 (the first of its burst, so frames behind it are dropped) |
| lost acknowledgement | 0 | 1 |
| not ready, 0.5..0.9 s | 0 | 2 |
| repeated request | 0 | 1 |
| short silence 1.0..1.4 s / long 3.1..3.5 s | 0 / 0 | 1 / 1 (the long one in the middle of a long answer) |

A register is read at least twice in a run, so a cached answer is seen.

## 5. Levels, checks and evidence

The validator (`link.evaluate`) reads `reader.log` and the plan only. The console is not graded.

| Check | L | W | Requirements | Reads | Participant can write? |
|---|---|---:|---|---|---|
| `build` | 1/2 | 1 | | compiler | no |
| `host-tests` | 1/2 | 1 | pure functions | host suite raw values (`labkit.hostjudge`) | weight 1, in-process forgeable |
| `framing` | 1/2 | 3 | R1 | `RX` | its bytes, the subject |
| `connect` | 1/2 | 3 | R2, R3 | `TX`, `RX` | its bytes |
| `reads` | 1/2 | 3 | R4 | plan values, `RX` | its bytes |
| `split` | 1/2 | 3 | R5 | `TX`, `RX` | its bytes |
| `sequence` | 1/2 | 3 | R6 | `TX`, `RX` | its bytes |
| `ignores` | 1/2 | 3 | R7 | noise steps, the next read, `RX` | its bytes |
| `run-completes` | 1/2 | 1 | | `STAMP`, `END`, Renode's exit, script marker | no |
| `long` | 2 | 3 | R4, R8 | plan values, `RX`, `EV dropped` | its bytes |
| `frame-size` | 2 | 2 | R8 | connect, `RX` | its bytes |
| `window-limit` | 2 | 3 | R9 | `TX` numbers, `RX` | its bytes |
| `window-used` | 2 | 3 | R10 | `TX` time, `RX` | its bytes |
| `not-ready` | 2 | 3 | R11, R12 | `TX`, `RX` | its bytes |
| `retransmit` | 2 | 3 | R13 | `EV dropped`, `EV lostack`, `RX` | its bytes |
| `once` | 1/2 | 2 | R14 | dup step, `RX`, `READ` | `READ` only by asking the harness |
| `idle-end` | 1/2 | 3 | R15 | silences, `RX` | its bytes |

Level 1 sums to 26 points, level 2 to 43.

**Level 1 since 30 December (lk13).** R14 and R15 are rules of level 1 too: the first persona round
passed six of six on the first judged run, the level had no time bound that meets another rule and
no state that lives across messages. The plan keeps its old steps and gets a repeated request after
the first one-frame read; before the last disconnect a silence of 3.1 to 3.5 s, a request that must
be refused, a new connect, and a read after 1.0 to 1.4 s that must be served. 13.4 to 14.7 s a run.
Six more wrong designs: `dup_accepted`, `no_idle`, `idle_500ms`, `idle_from_connect`,
`idle_keeps_numbers`, `dup_advances`; `idle_poll_100ms` is accepted. Seeds 1..1000 and 50001..51000:
23 of 23 wrong designs caught on every seed by their named check, reference and 6 alternatives pass
all. The whole text: `docs/SPEC-DELTA-lk13.md` on `stm32f4/meterlink`.

**Positive conditions.** A node that sends nothing fails every check but `run-completes` on every
seed (section 6): each check needs a least count of events it judged (`framing` 5 frames, `connect`
5 answers, `reads` 3, `split` 1, `sequence` 3 information frames, `ignores` 3 noise steps each
followed by an answered read, `long` 3, `frame-size` and `window-limit` 10 frames, `window-used` one
filled window of 3 or 4, `not-ready` one `ready` with data owed, `retransmit` 2 repetitions, `once`
an answered read before the dup, `idle-end` a refusal and an answer after the short silence).

**Void and FAIL.** A trusted line missing is void (`link.evaluate` raises `link.Void`: no `END`, a
`STAMP` short, a step line missing). A frame the firmware owes and does not send is a FAIL. The
reader's faults that depend on the firmware's frames (`EV dropped`, `lostack`, `busy`, `mute`) do
not happen for a firmware that sends none; the positive counts fail it.

**Level 2: what could hide the wrong behaviour, and how the plan prevents it (D5)**

| Check | What could hide it | Prevention | Proving wrong rows |
|---|---|---|---|
| `long` | a cached or fixed value; a wrong copy only on repetition | values drawn per request; every loss forces a repetition | `resend_wrong_data` |
| `frame-size` | a maximum of 64 passes if 64 is announced | level 2 announces at most 48 | `maxi_ignored` |
| `window-limit` | the announced window happens to be the fixed one | every plan has a window of 1 or 2 with a long read | `window_4` |
| `window-used` | a reader that acknowledges each frame at once makes stop-and-wait look like a window | the acknowledgement is held 40..60 ms, the limit is 25 ms; every plan has a window of 4; a sender whose numbers fail at the wrap from 7 to 0 is met by answers of 600 bytes or more | `stop_and_wait`, `ack_one`, `no_modulo` |
| `not-ready` | the message ends with the burst before `not ready`, or nothing is left to do after it | `not ready` only while the message is not whole; twice in a plan, one of them in an answer of 600 bytes or more | `rnr_as_rr`, `no_resume` |
| `retransmit` | a lost frame that is the last of a burst is repaired by sending the newest; window 1 makes every strategy the same | the lost frame is the first of its burst; a window of 2 or more exists in every plan; each repetition must hold all frames outstanding | `no_retransmit`, `t1_50ms`, `t1_600ms`, `t1_not_restarted`, `resend_newest`, `resend_oldest` |
| `once` | the repeated request is half a two-frame request and yields nothing anyway | the dup follows a one-frame read | `dup_accepted` |
| `idle-end` | the reader reconnects and the connect repairs everything | a read without a connect after the long silence; an unannounced short silence that must be survived | `no_idle`, `idle_500ms`, `idle_from_connect`, `idle_keeps_sending` |

A stop-and-wait firmware is a legal HDLC sender and is **not** accepted here: R10 asks for the
window to be used, because the window is what level 2 teaches.

**Completion and the processor budget.** The stamped trusted line is `<t_us> STAMP`. The budget is
not named here: step 4 measures the reference and the accepted alternatives and takes three times
the most (contract rule), and flies a never-sleeping row that must stay under half the plan.
Processor seconds do not prove "never sleeps" (LEDGER 28 Dec 07:54): the statement promises nothing
about busy waiting unless TurnKeeper's `idle` check is added, which this spec does not do.

**Gate items.** (a) about 220 and 110 lines estimated, counted in step 3. (b) the check table goes
into `docs/SCENARIO.md`. (c) EXPECTED from section 6, two seeds a row. (d) no `__arm__` in any
patch. (e) labkit 1.7.0 or newer. (f) baseline measured per level. (h) `docs/margins.json` from
reference runs; R9 is a counted limit. (i) `labkit.sandbox`, `trusted-inputs` over `main.c`, the
UART and register code, `include/`, `prj.conf`. (j) `labkit.completion`. (m) one machine; two
equal reference rows compare `reader.log`; `evidence_files: ["reader.log"]`.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each mutant is the reference with one change. "Caught" = share of seeds on which at least one check
fails; "also" = the other checks that fail in the same runs, with shares. A check not listed passes.
Shares are of seeds 1..1000; seeds 50001..51000 are given where they differ by 0.01 or more.

**Correction (30 Dec, after `lk10`):** `link.Node` repeats an unacknowledged frame after T1 at level 1
as well, and the level 1 reference in C has no timer (R13 is level 2). The "also" columns of the
level 1 table are therefore too small in some rows (`ns_zero`, `address_ignored`, `no_stuff`,
`fcs_unchecked`). With `link.T1` out of reach the model equals the twin in 37 of 38 flown rows; the
named checks and the accepted alternatives do not change (600 seeds: every mutant fails its named
check, every alternative passes).

**Level 1 (15)**

| # | Mutant | The change | Named check: share | Caught | Also (share) | Seeds 50001.. where different |
|---:|---|---|---|---:|---|---|
| 1 | `crc_init_zero` | check started at 0 | `framing` 1.000 | 1.000 | connect:1.000 ignores:1.000 reads:1.000 sequence:1.000 split:1.000 |  |
| 2 | `fcs_high_first` | check sent high byte first | `framing` 1.000 | 1.000 | connect:1.000 ignores:1.000 reads:1.000 sequence:1.000 split:1.000 |  |
| 3 | `no_unstuff` | received `7D` not undone | `reads` 1.000 | 1.000 | connect:0.061 ignores:1.000 sequence:1.000 split:1.000 |  |
| 4 | `no_stuff` | sends without stuffing | `framing` 1.000 | 1.000 | connect:0.047 ignores:0.520 reads:1.000 sequence:0.712 split:1.000 | ignores 0.566, sequence 0.725 |
| 5 | `fcs_unchecked` | check not verified | `ignores` 1.000 | 1.000 | reads:1.000 sequence:0.870 split:0.135 | sequence 0.848 |
| 6 | `address_ignored` | address not looked at | `ignores` 1.000 | 1.000 | reads:1.000 sequence:1.000 |  |
| 7 | `nr_stuck` | `R` never advances | `sequence` 1.000 | 1.000 | ignores:1.000 reads:1.000 split:1.000 |  |
| 8 | `ns_zero` | `S` left 0 | `sequence` 1.000 | 1.000 |  |  |
| 9 | `seq_not_reset` | numbers not reset at connect | `sequence` 1.000 | 1.000 | reads:1.000 split:1.000 |  |
| 10 | `no_reassembly` | each frame taken as a whole request | `split` 1.000 | 1.000 | reads:1.000 |  |
| 11 | `no_partial_rr` | no `ready` for half a request | `split` 1.000 | 1.000 |  |  |
| 12 | `cached_value` | register read once, then remembered | `reads` 1.000 | 1.000 | ignores:1.000 split:1.000 |  |
| 13 | `no_refuse` | serves without a connection | `connect` 1.000 | 1.000 | reads:0.007 sequence:1.000 split:0.003 |  |
| 14 | `disc_ignored` | ignores disconnect | `connect` 1.000 | 1.000 | reads:0.010 sequence:1.000 split:0.005 |  |
| 15 | `flag_not_reused` | needs a new flag to open after a closing one | `ignores` 1.000 | 1.000 | reads:1.000 sequence:1.000 split:1.000 |  |

**Level 2 (19)**

| # | Mutant | The change | Named check: share | Caught | Also (share) | Seeds 50001.. where different |
|---:|---|---|---|---:|---|---|
| 16 | `stop_and_wait` | one frame at a time | `window-used` 1.000 | 1.000 |  |  |
| 17 | `window_4` | always a window of 4 | `window-limit` 1.000 | 1.000 |  |  |
| 18 | `maxi_ignored` | frames of 64 whatever announced | `frame-size` 1.000 | 1.000 |  |  |
| 19 | `rnr_as_rr` | `not ready` taken as `ready` | `not-ready` 1.000 | 1.000 | connect:0.004 retransmit:0.016 window-used:0.013 |  |
| 20 | `no_resume` | on `ready` waits for its timer | `not-ready` 1.000 | 1.000 | idle-end:1.000 ignores:1.000 long:1.000 once:1.000 reads:1.000 retransmit:0.489 split:1.000 window-used:1.000 |  |
| 21 | `no_retransmit` | no time-out | `retransmit` 1.000 | 1.000 | idle-end:1.000 ignores:1.000 long:1.000 not-ready:0.232 once:1.000 reads:1.000 split:1.000 window-used:1.000 | not-ready 0.215 |
| 22 | `t1_50ms` | time-out 50 ms | `retransmit` 1.000 | 1.000 | window-used:0.001 |  |
| 23 | `t1_600ms` | time-out 600 ms | `retransmit` 1.000 | 1.000 |  |  |
| 24 | `t1_not_restarted` | timer not restarted by an acknowledgement or a send | `retransmit` 1.000 | 1.000 |  |  |
| 25 | `ack_one` | one frame acknowledged per `ready`, not all up to `R` | `window-used` 1.000 | 1.000 | ignores:0.826 retransmit:0.986 sequence:0.826 | ignores 0.839, sequence 0.839 |
| 26 | `resend_newest` | time-out sends the newest only | `retransmit` 1.000 | 1.000 | connect:0.017 ignores:0.826 long:1.000 once:0.826 reads:0.826 sequence:0.826 split:0.826 | ignores 0.839, once 0.839, reads 0.839, sequence 0.841, split 0.839 |
| 27 | `resend_oldest` | time-out sends the oldest only | `retransmit` 1.000 | 1.000 | connect:0.001 idle-end:0.015 ignores:0.063 long:0.135 once:0.034 reads:0.054 sequence:0.053 split:0.027 window-used:0.009 | long 0.149 |
| 28 | `resend_wrong_data` | sends again the current place in the message, not the old bytes | `long` 1.000 | 1.000 |  |  |
| 29 | `no_modulo` | window computed without modulo 8 | `window-used` 1.000 | 1.000 |  |  |
| 30 | `dup_accepted` | a request received again is answered again | `once` 1.000 | 1.000 | connect:0.014 sequence:1.000 |  |
| 31 | `no_idle` | never gives the connection up | `idle-end` 1.000 | 1.000 | connect:0.037 long:0.011 reads:0.011 retransmit:0.007 sequence:1.000 window-used:0.011 | connect 0.026 |
| 32 | `idle_500ms` | gives up after 0.5 s | `idle-end` 1.000 | 1.000 | ignores:1.000 long:1.000 not-ready:1.000 once:1.000 reads:1.000 retransmit:0.489 split:1.000 window-used:1.000 |  |
| 33 | `idle_from_connect` | timer started at connect only | `idle-end` 1.000 | 1.000 | ignores:1.000 long:0.928 not-ready:0.288 once:1.000 reads:1.000 split:1.000 window-used:0.928 | long 0.939, not-ready 0.298, window-used 0.939 |
| 34 | `idle_keeps_sending` | gives up but goes on repeating frames | `idle-end` 1.000 | 1.000 | connect:0.022 frame-size:0.004 long:0.008 not-ready:0.008 reads:0.008 retransmit:0.008 sequence:0.788 window-used:0.008 | sequence 0.769 |

**Nothing done** (every seed)

| Level 1 | framing | connect | reads | split | sequence | ignores | run-completes |
|---|---|---|---|---|---|---|---|
| `silent` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass |

| Level 2 | framing | connect | reads | split | sequence | ignores | run-completes | long | frame-size | window-limit | window-used | not-ready | retransmit | once | idle-end |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `silent` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |

**Accepted alternatives** (share of seeds that pass every check, seeds 1.. / 50001..)

| Alternative | Differs from the reference in | L1 | L2 |
|---|---|---|---|
| `reference` |  | 1.000 / 1.000 | 1.000 / 1.000 |
| `poll_10ms` | bytes looked at every 10 ms | 1.000 / 1.000 | 1.000 / 1.000 |
| `slow_15ms` | acts 15 ms after each frame | 1.000 / 1.000 | 1.000 / 1.000 |
| `rr_always` | a `ready` before each answer | 1.000 / 1.000 | 1.000 / 1.000 |
| `extra_flags` | flags before each frame | 1.000 / 1.000 | 1.000 / 1.000 |
| `t1_250ms` | time-out 250 ms | - | 1.000 / 1.000 |
| `relative_waits` | timers end late by a tick, not early | - | 1.000 / 1.000 |
| `idle_poll_100ms` | idle time looked at every 100 ms | - | 1.000 / 1.000 |
| `half_frames` | information fields of half the maximum | - | 1.000 / 1.000 |
| `paced_5ms` | one frame each 5 ms | - | 1.000 / 1.000 |
| `paced_all_5ms` | the same, also when frames are sent again | - | 1.000, seeds 1..100 |

    seeds 1..1000 SUMMARY level 1: reference pass 1000/1000, mutants caught on every seed 15/15, alternatives passing every seed 4/4
    seeds 1..1000 SUMMARY level 2: reference pass 1000/1000, mutants caught on every seed 19/19, alternatives passing every seed 9/9
    seeds 50001..51000 SUMMARY level 1: reference pass 1000/1000, mutants caught on every seed 15/15, alternatives passing every seed 4/4
    seeds 50001..51000 SUMMARY level 2: reference pass 1000/1000, mutants caught on every seed 19/19, alternatives passing every seed 9/9

`run-completes` passes for a silent node: the reader's run ends whatever the firmware does. A
never-sleeping firmware is not in the host model (no processor time there); step 4 flies it.

The host cases of the pure functions use frames a correct station sends or drops, and no case pins
a time-out, a window policy or a frame size.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/ml_io.c`, `include/meterlink.h`,
`prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/ml_frame.c`, `src/meterlink.c`.

```c
#define ML_FLAG 0x7E
#define ML_ESC 0x7D
#define ML_BODY_MAX 68
#define ML_INFO_MAX 64
#define ML_VALUE_MAX 900
enum { ML_CONNECT = 0x93, ML_DISCONNECT = 0x53, ML_ACCEPT = 0x73, ML_REFUSED = 0x1F,
       ML_RR = 0x01, ML_RNR = 0x05 };

struct ml_frame { uint8_t addr, ctrl, len; uint8_t info[ML_INFO_MAX]; };
struct ml_rx    { uint8_t buf[ML_BODY_MAX + 1]; uint8_t n; bool open, esc; };  /* zeroed = empty */

/* given (ml_io.c). The receive interrupt is the harness's and only queues the bytes. */
bool     ml_byte_get(uint8_t *b, uint32_t wait_us);        /* 0 and a poll are allowed */
void     ml_send(const uint8_t *p, size_t n);              /* returns when handed over */
uint32_t ml_now_us(void);
uint8_t  ml_address(void);
size_t   ml_reg_read(uint16_t reg, uint8_t *out, size_t max);   /* the value now; its length */

/* ml_frame.c, the student's (pure, in the host suite) */
uint16_t ml_fcs(const uint8_t *p, size_t n);
size_t   ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len);
bool     ml_rx_byte(struct ml_rx *rx, uint8_t byte, struct ml_frame *out);
bool     ml_may_send(uint8_t vs, uint8_t va, uint8_t window);      /* L2 */
uint8_t  ml_acked(uint8_t nr, uint8_t va, uint8_t vs);             /* L2: frames newly taken */

/* meterlink.c, the student's */
void     ml_run(void);                                     /* called by main in its own thread */
```

Worked examples (from `link.py`; address `0x21`):

| Function | Examples |
|---|---|
| `ml_fcs` | `123456789` -> `906E`; one byte `00` -> `F078` |
| `ml_build` | connect (window 4, field 48) `7e 21 93 04 30 c8 5f 7e`; its acceptance `7e 21 73 04 30 69 56 7e`; `ready`, R=1 `7e 21 21 27 05 7e`; disconnect `7e 21 53 b2 55 7e`; refused `7e 21 1f da dd 7e`; information `01 02 10 7e`, S=0, R=0 `7e 21 00 01 02 10 7d 5e af d0 7e` |
| `ml_rx_byte` | those byte by byte -> address, control, information; one bit changed -> nothing; 5 bytes of a frame and then a whole frame -> the whole frame only; `... 7d 7e` -> nothing |
| `ml_may_send` (vs, va, window) | (1, 6, 4) yes; (2, 6, 4) no |
| `ml_acked` (nr, va, vs) | (7, 6, 2) 1; (2, 6, 2) 4; (3, 6, 2) 0 |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | about 8 s (L1), 31..37 s planned end (L2) | section 4 |
| Renode wall | about 8 s (L1), 20 to 30 s (L2) | estimate from TurnKeeper's section 8, not measured |
| Whole evaluation | about 30 s (L1), 60 s (L2): build, host suite, Renode, validator | estimate |
| Host study | 1000 seeds, both levels, all variants: about 6 min a base on two processes | `link.py`, this task |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `ReaderPeer.cs` (plan, steps, faults, registers, log), `ml_io.c`, `main.c`, a smoke firmware with switches, the measurements of section 9 and the first risk | every assumed constant has a number and a run id; `link.evaluate` judges the model's log |
| 2 | plan writer from `link.draw`, validator from `link.evaluate`, `grade.py`, host suite | 1000 seeds in range; a truncated log is void |
| 3 | the reference in C for both levels, starters | 40 seeds a level pass, margins at least 25 %, typed lines counted per level |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, budget, never-sleeping row | reference passes; starter passes its baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause; the gate is the goal check |

## 9. Measured, assumed, unmeasured

**Measured elsewhere** (on TurnKeeper's harness, not on this one). `docs/TRUSTED.md` and
`docs/SPEC-DELTA-bn03.md` are on `turnkeeper/scenario` at `57b876ca`.

| Constant | Value | Run and place |
|---|---|---|
| harness tick; `k_timer` and absolute sleeps end up to 0.5 ms early, relative ones up to 0.5 ms late | 500 us | measured, bn02-p1 ([`../turnkeeper/SPEC.md`](../turnkeeper/SPEC.md):488); measured, bn03-q4 (`docs/TRUSTED.md`:104) |
| a model byte, stamped every 260 us | 260 us | measured, bn03-q2 (`docs/TRUSTED.md`:101) |
| last model byte to the firmware's first byte, blocking receive | 16 us in the model (14 median, 17 most) | measured, bn03-q2 (`docs/TRUSTED.md`:102; `SPEC-DELTA-bn03.md`:23) |
| handing over 21 bytes | 5 us | measured, bn03-q2 (`SPEC-DELTA-bn03.md`:25) |

**Assumed, step 1 measures, before any limit is final**

| What | In the model | Measurement |
|---|---|---|
| a firmware byte: virtual time, order and completeness at the C# UART for a burst of four 64-byte frames | 0 us; all seen, in order | one burst of 300 and 1000 bytes; the log's stamps and bytes |
| reader bytes lost while the firmware is inside a long send | none | 1000 frames sent into bursts |
| `ml_reg_read` of 900 bytes from model registers, and its number of register accesses | 0 us | stamps of `READ` and the first byte (LEDGER 28 Dec 05:14: a model register access is dear) |
| processor time of the check over 900 bytes | 0 us | the same stamps |
| processor seconds of a reference run and of a spinning one | none | step 4 |
| wall of an evaluation | section 8 | 10 runs a level |
| the reader's delay of 40..60 ms, the gaps and the step limits | choices | not measurements; check no step of the reference ends at its limit |

**The first risk, as a question:** *do the C# reader's triggers (the k-th frame lost, not ready at
the n-th acknowledgement, the silence at the first one) fall on the same frames around a C firmware
as around the model's node, so that each wrong firmware fails its own row and not one that depends
on the draw?* They count what the firmware sends, and section 6 rests on it. Measurement: step 1
flies the smoke firmware with switches `stop_and_wait`, `rnr_as_rr`, `resend_oldest`, `t1_50ms`,
`idle_from_connect` on 5 seeds each and compares the failed check sets with `link.py`'s. It serves
if every named check fails on every seed and no check appears that section 6 does not list.

**Second risk:** level 1's size (about 220 lines with the 20 %, in two files); and one fault (no
resume after `ready`, a lost connection) fails seven checks at once, so the statement must say which
check to read first. A persona pilot shows both.

**Not observable on the twin:** bit time and baud rate, inter-character gaps, turn-around of a
half-duplex head, collisions, echo, noise below a byte (D6).

## Margins

Worst value over 1000 seeds a base, reference and then the accepted alternative nearest the limit.
Microseconds.

| L | Quantity | Limit | Reference | Margin | Class | Worst alternative | Its margin |
|---:|---|---:|---:|---:|---|---|---:|
| 1, 2 | first byte of an owed answer | 100000 | 16 | 100.0 % | fixed by construction | 15000 `slow_15ms` | 85.0 % |
| 2 | window filled | 25000 | 16 | 99.9 % | quantised (tick) | 15016 `paced_5ms` | 39.9 % |
| 2 | first frame after `ready` | 100000 | 16 | 100.0 % | fixed by construction | 15000 `slow_15ms` | 85.0 % |
| 2 | sent again, least | 150000 | 199501 | 33.0 % | quantised (tick) | 199501 | 33.0 % |
| 2 | sent again, most | 350000 | 200000 | 42.9 % | quantised (tick) | 250000 `t1_250ms` | 28.6 % |
| 2 | last frame into a silence, most | 2800000 | 1800016 | 35.7 % | counted in 200 ms steps | 2000016 `idle_poll_100ms` | 28.6 % |
| 2 | silence survived, the longest drawn (firmware's 2 s must exceed it) | 1400000 | 2000000 | 42.9 % over | drawn | 2000000 | 42.9 % over |

No accepted alternative is within one tick (500 us) of a limit. The nearest is `t1_250ms`, 100 ms
under 350 ms. R9's window and R8's size are counts.

## Decisions bent

1. **D3, "every run holds".** Level 1 runs hold short reads, the two-frame request, the wrong
   check, the cut and foreign frames and a disconnect with a later connect. Long reads, not ready,
   the losses and the silences are level 2's (D4), and are in every level 2 run.
2. **D2, "connect and disconnect".** A refusal frame (`1F`) was added: without it "the connection is
   over" cannot be seen from the reader's side.
3. **D4, level 1 "single-frame reads".** Level 1 also sends `ready` for half a request (R5), which
   is the one use of a supervisory frame at level 1.
4. **D1, the model plays a plan.** A step starts when the one before is done or out of time, not at
   an absolute drawn instant: fixed instants left gaps longer than the 2 s time-out after a fast
   answer. The stamps and the end stay by the clock.
5. **D5.** `window-used` also asks the firmware to fill the window within 25 ms; a stop-and-wait
   sender is rejected although the style's standard would allow it.
6. **D9, "measured".** The brief names `factory/kit/TRUSTED.md`; no such file exists in the tree or
   its branches. The constants are cited from TurnKeeper's `docs/TRUSTED.md` and SPEC.
7. **D8, `resend_oldest`** (send only the oldest again) was first an alternative. It failed on 5 %
   of draws by running out of time, a verdict of chance, so R13 asks for all frames and it is a
   mutant.
