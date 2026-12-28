# TurnKeeper: a master on a token-passing bus (design spec)

Branch `dev/turnkeeper-spec`; scenario branch when built `stm32f4/turnkeeper` (working name); task
bn02. Status: spec. One STM32F4 machine, one trusted C# model on its UART (`BusPeer.cs`, built in
step 1 from the spike's). Host model [`bus.py`](bus.py), tests [`test_bus.py`](test_bus.py), C
sketch for the line count [`sketch_turnkeeper.c`](sketch_turnkeeper.c). Numbers are from
`python bus.py --runs 1000 --jobs 2` (seeds 1..1000) and `--first 50001`. "bn01" is
[`../../spikes/mstp-probe/README.md`](../../spikes/mstp-probe/README.md), "bn02" is
[`../../spikes/mstp-probe2/README.md`](../../spikes/mstp-probe2/README.md), "facts" the table
`mstp-probe/MSTP-FACTS.md`. No model, harness or reference of the scenario has flown: every verdict
below is the host model's.

> **28 Dec 09:15, after bn06 (reviewer).** Build step 5 accepted; TurnKeeper is of record
> (`turnkeeper/scenario` `00758650`, images `bn06-l1/-l2` from `23dffb69`). Rerun: `pytest
> trusted/model tests` 239 passed; `labkit.matrix compare` per level: 21 and 23 mutants, 0
> survivors, 2 `not-required` (`wait_20ms`, `wait_38ms`), 5 red-team rows, 6 and 13 solutions,
> mismatch 0; the hub's gate: every item PASS at both levels except (g), no persona round. Not
> rerun: any pod. `idle` is adopted (decision 13): the bench writes `<t> LOAD <instructions> <MIPS>`
> with each `STAMP`; two pods give the same counts; reference and alternatives at most 0.031
> (`cycle_compare`), the three never-sleeping loops 1.0000; limit 0.50, weight 1, totals 32 and 55.
> Decisions: (19) `idle`'s weight stays 1: a node that does everything else right and busy-waits
> fails with 31 of 32, which is what it is worth; (20) budgets stay 40 and 60 s; (21) a complete
> run without `LOAD` lines is void (accepted: a missing trusted line is the lab's fault); (22) the
> text of `run-completes` on a budget stop past half is set through a private field of the kit: the
> kit gets a call for it with its next version, the scenario's code then follows; (23) four rows of
> the first EXPECTED were corrected to what flew, causes in `docs/SPEC-DELTA-bn06.md`; (24) an IDE
> image must not carry `trusted/model/bus.py`.
>
> **28 Dec 07:54, after bn05 (reviewer).** Build step 4 accepted as partial (`turnkeeper/scenario`
> `eff52945`, images `bn05e-l1/-l2` from `cca7fbf6`). Rerun: `pytest trusted/model tests` 160
> passed; the tables of `bn05-e-rows-l1/-l2` read row by row (references 21 of 21, graded starters
> `host-tests` on 20 of 20, every wrong firmware its expected checks at both seeds and graded, five
> alternatives pass). Not rerun: any pod. What is not met: the `K_NO_WAIT` loop passes every check
> on 19.5 of 40 and 39.0 of 60 processor s, and the register loop is void every time. Decisions for
> step 5: (13) processor seconds cannot carry "never sleeps"; a check `idle` is probed first: load =
> instructions executed (the bench already reads `ExecutedInstructions`) over what a never-idle
> processor executes in the same virtual time, limit 0.50, adopted only if the count repeats
> between pods, the reference and alternatives are at most 0.375 and every never-sleeping loop at
> least 0.625; (14) with `idle`, a run the budget stops past half of its plan fails instead of
> voiding when `idle` fails on it (decided in `grade.py`, not in the kit); (15) without `idle`, the
> `K_NO_WAIT` row is `pass note=measurement` as StackWatch's `plain_loop` and the statements keep
> their sentences; (16) budgets stay 40 and 60 s; (17) baselines `build`, `trusted-inputs`, the
> reading order and `single_reader` hold; (18) an IDE image must not carry `trusted/model/bus.py`.
>
> **28 Dec 05:28, after bn04 (reviewer).** Build steps 2 and 3 accepted (`turnkeeper/scenario`
> `367d12b6`). Rerun: `pytest trusted/model tests` 118 passed; `proof.py` on `bn04-proof2-l1` and
> `-l2`: 40 of 40 runs pass every check at each level, pair equal, smallest margin 28.6 % (tokens
> between polls, 50 against 70); the study at 40 seeds on bases 1 and 50001 (wrong 20/20, accepted
> 4/4 and 10/10, tolerated 2/2). Not rerun: any pod, the 300-seed study. Typed lines 159 and 186.
> Decisions for step 4: (6) `tk_point_read` may be called from any thread, the statement says so;
> (7) one reader thread with a queue of two is a legal design and is flown as an accepted
> alternative; (8) the declared baseline is `build`, `trusted-inputs` at both levels if measured so
> on 20 seeds (each starter's host suite is red, no run flies), superseding section 5's
> `run-completes`; what level 1's solution does on a level 2 plan (`turn` fails, `ignores` on some
> seeds) goes into the statement and the instructor's page; (9) each statement gives an order in
> which to read failing checks, proven on the wrong firmwares flown; (10) budgets are three times
> the reference's most on the image, expected 50 and 110 s; (11) the check values stay the
> student's; (12) rows of a settle sleep are taken from the twin, the model delays each frame on
> its own. Where the model's level 1 node reads a slow point in no time the twin is right.
>
> **28 Dec 03:40, after bn02 (reviewer).** Accepted as the design. Rerun: `pytest` 76 passed;
> `bus.py --runs 40` on bases 1 and 50001 gives the summary lines below (the two 1000-seed runs are
> the worker's, 30 minutes each, not rerun). Decisions: (1) the scenario branch is
> `turnkeeper/scenario`, not `stm32f4/turnkeeper`; (2) `wait_20ms` (8 % over the window's lower edge)
> and a 38 ms wait pass but are outside what the statement asks: they are "tolerated", not accepted
> alternatives, and no row of EXPECTED may rest on them passing; (3) `relative_waits` is no
> alternative at level 1, where nothing waits by a timer; (4) the never-sleeping row's 25 processor
> seconds a virtual second is an assumption that StackWatch measured at 95: step 1 measures it before
> a budget is named; (5) the statement always says which check to read first. Nothing of the scenario
> has flown: sections 5 and 6 are the host model's verdicts until step 1's first risk is settled.

The design is fixed by the task brief D1 to D10. What was bent is listed at the end.

## 1. Story, goals, what the student writes

**This statement is the standard.** The rules are *in the style of* MS/TP (BACnet's token-passing
serial link); every number is named here and the lab grades these rules, not the real standard. The
constants were taken from an open implementation, not from the standard's text, which was not
available. Known differences (facts table): addresses 0..15 (the standard: 0..127); a sender waits
25 to 30 ms for the next station (standard 20, up to 35; the implementation 35); a reply is due in
250 ms (the implementation 245); a cut frame is dropped after 60 ms of silence (standard: 60 bit
times); the rule for a master that is alone is this lab's; no extended frames, no zero
configuration, no automatic baud rate; the payload is not BACnet's; no rule in bit times.

The fan-coil controller of a stairwell landing (one STM32F4 Discovery, Zephyr 4.4.1) sits on the
office RS-485 bus with other controllers. No station is the master: whoever holds the token talks.
The controller takes its turn, passes the token on, answers when it is polled or asked for a value,
and keeps the bus alive when a neighbour dies or the token is lost.

Learning goals:
1. medium access among equal masters: a token, a successor, silence as the only signal;
2. framing on a byte stream: preamble, length, two check values, resynchronising;
3. deadlines in milliseconds on an RTOS with a 500 us tick;
4. not reacting to what is not yours;
5. keeping slow work (a 300 ms sensor read) out of the protocol's way (level 2);
6. fault handling in a distributed protocol: lost token, dead successor, new master, being alone.

**Level 1, "take your turn":** the frame codec (pure, host suite), answer a poll, use the token and
pass it to the successor you are told, answer a request, send your queued reports, ignore the rest.
**Level 2, "keep the bus alive":** make a lost token in your slot, watch your successor and find a
new one, poll for new masters, Reply Postponed and the deferred data, the sole master.

The harness owns `main.c`, the UART with its receive interrupt, the point registers, the report
queue, `include/` and `prj.conf`. The student writes `src/tk_frame.c` (pure) and
`src/turnkeeper.c` (`tk_run`). A red host suite ends the run before Renode.

**Typed lines**, counted from `sketch_turnkeeper.c` (C written for the count, never compiled;
non-blank). The last four estimates came out 16 % low to 50 % high; 16 % is added for the worst low
one and 20 % is shown as StackWatch did.

| File | L1 (from empty) | L2 adds (lines not already in L1) |
|---|---:|---:|
| `src/tk_frame.c` | 91 | 9 |
| `src/turnkeeper.c` | 60 | 129 |
| counted | **151** | **138** |
| +16 % / +20 % | **175 / 181** | **160 / 166** |

Level 1 is at the 180 line: the starter gives signatures and includes, which the count contains
(about 15 lines), so it is expected under. If step 3 measures more than 180, the starter gives the
two check-value functions (22 lines); what is lost is the one place where a student computes a CRC
from a polynomial. Level 2 is over 60 and under 250.

**What the twin cannot see** (drafted for the statement): "On this emulator a UART byte takes no
time: eight bytes you send arrive within 2 to 8 us (bn01). So collisions, byte times, the
turnaround delay (40 bit times, 1.04 ms), the gap between your bytes and the RS-485 driver enable
are not graded and you need none of them here; on a real board you would. The other stations'
bytes take 260 us each. Noise below a byte does not exist."

## 2. Topology and the model

```
  STM32F4 (given main.c, receive ISR, access code;          USART2            BusPeer.cs
           student tk_frame.c, turnkeeper.c)        <------------------>  all other masters,
  point, report and address registers               <------------------>  the requester; bus.log
  console: not graded
```

- One machine: rule 12 (quantum lateness between machines) does not apply.
- Rule 13 (pin plan): no GPIO interrupt input is used; the model talks over the UART and registers.

**The model** plays every other station from a plan drawn from `TK_SEED`; the firmware never sees
the seed. Simplifications against the facts table, to be written the same way in `BusPeer.cs`: a
model master passes to the next station of the ring above it (it does not discover it), never polls
for new masters, does not use the library's reply timeouts beyond the request it sent, passes over
a successor that stayed silent after one retry, and makes a lost token in its own slot by a poll. A
station that joins makes no token until it has been given one. All planned events happen when a
model master next holds the token after the planned instant, except death of the whole ring and
joins.

**Log** (`bus.log`, `<t_us> ...`): `TX <station> <hex>` a model byte, `RX <hex>` a firmware byte
(these two are all the validator needs; `bus.py` writes whole frames as `TXF`/`RXF` and reads both
forms), `EV <name> ...` a planned event, `READ <point> <value>` the harness's read of a point,
`STAMP` every 100 ms by the model's own clock (the line `labkit.completion` reads), `END`.

## 3. Interface and requirements

Build: the harness's `prj.conf` sets a 2000 Hz fixed tick (`CONFIG_TICKLESS_KERNEL=n`).

**A frame:** `55 FF`, type, destination, source, length high, length low, header check; if length
is not 0, the data, data check low byte, data check high byte. Header check: CRC-8, reflected
polynomial `0x81`, start `0xFF`, over type to length, sent inverted. Data check: CRC-16, reflected
`0x8408`, start `0xFFFF`, over the data, sent inverted, low byte first. Types: 0 token, 1 poll for
master, 2 reply to poll, 5 data expecting reply, 6 data, 7 reply postponed. Data of frames for you
is 16 bytes or fewer; frames for others are up to 501 and must be counted through.

**The application** (this scenario's own): a request is type 5, data `01 point tag`. The answer is
type 6, data `81 point tag value_hi value_lo`. A report from the queue is type 6 to the address the
queue gives, data as given. Points `0x80..0xFF` are slow (the read sleeps about 300 ms).

| # | L | Requirement | Limit (validator) | Source of the number |
|---|---|---|---|---|
| R1 | 1 | Frames you send are well formed, from your address | exact | frame format |
| R2 | 1 | You send only while you hold the token, or in answer to a poll or request for you | order | D2 |
| R3 | 1 | First byte within 15 ms of a token for you; the token goes on to your successor | 15 ms | facts T4 |
| R4 | 1 | One queued frame per token at most | count | facts C4 |
| R5 | 1 | A poll for you is answered within 15 ms | 15 ms | facts T4 |
| R6 | 1 | A request for you is answered, with a value read after the request, within 250 ms | 250 ms | facts T5 |
| R7 | 1 | A queued report is sent, once, with a token | at most 6 tokens received in between (counted) | the reference's longest wait is 4 |
| R8 | 1 | Frames with a wrong header or data check, for others, broadcast requests, and anything inside another frame's data draw nothing | exact | D3 |
| R9 | 1 | An unfinished frame is dropped after 60 ms without a byte (20..90 ms pass) | gaps of 2..12 ms kept, 130..200 ms dropped | bn02 P2 |
| R10 | 2 | If the bus is silent, make the token at 500 ms + 10 ms x your address | first byte in [slot - 4 ms, slot + 6 ms] | facts T1, T2; bn01 Q2 |
| R11 | 2 | If the successor does not start within 25 to 30 ms, send the token once more, and only once | each wait in [18, 42] ms | facts T3, C2; bn02 P1 |
| R12 | 2 | Then poll upwards from the dead station, address by address (wrap after 15, skip yourself), one each 25..30 ms; the first that answers is your successor | each wait in [18, 42] ms, order exact | D2 |
| R13 | 2 | Every 50 tokens, or oftener but not oftener than every 25, poll one address between you and your successor; a master that answers gets the token | 16..70 tokens between polls (counted); a new master has it within 300 tokens received | facts C1 |
| R14 | 2 | A slow point: Reply Postponed within 250 ms | 250 ms | facts T5 |
| R15 | 2 | Its data goes with a token, when ready, freshly read | at most 4 tokens received with it ready (counted) | D3 |
| R16 | 2 | Alone on the bus, keep sending your reports and poll one address at least every 300 ms; a new master gets the token | report within 600 ms; master within 7 s | bn02 P3 |

R9 to R16's waits are expressed to the student as written; the validator's windows are wider by the
clock's grain.

**Where the designs next to each timed limit land** (bn01, bn02, host model)

| Limit | Accepted, nearest | Rejected, nearest | Note |
|---|---|---|---|
| first byte, 15 ms | a 10 ms wait after every frame: 10.0 ms (33 % under); a 1 ms poll: 1.0 ms | a main loop that sleeps 20 ms (33 % over) | event driven: 16 us |
| reply, 250 ms | answers 10 ms late: 96 % under | a slow point answered when read, 300 ms (20 % over) | the rejected one is also without Reply Postponed |
| successor wait, [18, 42] ms | relative 30 ms: 30.5 ms (27 % under 42); 20 ms by a timer: 19.5 ms (1.5 ms over 18) | 100 ms (mutant) | a 38 ms wait passes; outside the statement, admitted |
| slot, [-4, +6] ms | sleep to a tick: -0.5 ms; relative: +0.5 ms; cycle compare: 0 | no slot: -20 ms at least (address 2 or more); one slot off: +-10 ms | 35 % and 55 % of a slot spare |
| frame abort, (12, 130) ms | 25 ms and 90 ms (both flown in the model); the library's 95 ms (27 % under 130) | 5 ms; none | bn02 P2 saw 45 and 95 ms on the twin |
| poll every 16..70 tokens | 25 and 50 | every token | counted |
| new master alone, 7 s | one address each 300 ms: 4.8 s (31 % under) | never polls | the reference 2.9 s |

**Free design choices (D7).** How the bytes are taken (blocking on the queue, or a 1 ms poll); the
wait method of the silence timer (relative timeout, absolute sleep, cycle compare); a fast point
answered at once or postponed; which address of the gap is polled and how the maintenance polls are
spread; the alone interval; a lost token made by a poll or by a token to the known successor; one
thread or a receive thread and a token thread (in the model: up to 10 ms of latency); where the
slow read runs. The search order (R12) is not free: it is what defines the ring.

## 4. Stimulus

`TK_SEED` draws. Each level has its own draw. Your address 2..4; initial successor two above it
(told by `tk_successor()`); three model masters above; think time 3..6 ms per master.

| Draw | L1 (8 s) | L2 (26 s) |
|---|---|---|
| noise frames, each kind once (bad header token, bad header poll, bad data request, broadcast request, request for another, 300-byte frame with a token frame inside, poll for another) | 7, before 5.5 s | 7, before 2.2 s |
| requests (fast / slow) | 6 / 0 | 5 fast + 4 slow, two of the slow in one holding of one requester |
| frames with a gap: kept (2..12 ms) / dropped (130..200 ms) then a poll | 3 / 3 | 1 / 1 |
| extra polls for you | 3 | 1 |
| queued reports | 7 (two at once, last) | 8 (two pairs) |
| successor dies | - | 2.4..2.6 s |
| new master joins in your gap (address + 3) | - | 3.4..3.8 s |
| a station takes the token and dies (lost token) | - | 10.5 s and 12.8 s |
| every other station dies (after it next hands you the token) | - | 14.6..14.9 s |
| new master joins while you are alone | - | 17.5..18.5 s, any address |

L2 is 26 s because the three slowest things need it: finding a master in the gap (150 tokens), a
full search when alone (0.4 s) and finding a master when alone (up to 7 s).

## 5. Levels, checks and evidence

The validator (`bus.evaluate`) reads `bus.log` and the plan only; it judges files read back
(`test_judges_byte_lines_read_back_from_files`). The console is not graded. It can also apply the
frame rules to the spike's logs (`--frames-only`): the three seeds of bn01-q3a have 1591, 2160 and
1777 firmware frames, none badly formed and no token or poll left unused; the full judge cannot
read them (plan format `MSTPPLAN 1`, no `READ` lines, the spike's payload).

| Check | L | W | Requirements | Reads | Participant can write? |
|---|---|---:|---|---|---|
| `build` | 1/2 | 1 | | compiler | no |
| `host-tests` | 1/2 | 1 | pure functions | host suite raw values (`labkit.hostjudge`) | weight 1, in-process forgeable |
| `frame-check` | 1/2 | 3 | R1 | `RX` | its bytes, the subject |
| `turn` | 1/2 | 3 | R2 | `RX` against `TX`, `EV` | its bytes |
| `token` | 1/2 | 3 | R3 | `TX` token, `RX` | its bytes |
| `one-frame` | 1/2 | 3 | R4 | `RX` | its bytes |
| `poll-answer` | 1/2 | 3 | R5 | `TX` poll, `RX` | its bytes |
| `reply` | 1/2 | 3 | R6 | `EV req`, `READ`, `RX` | `READ` only by asking the harness |
| `outbox` | 1/2 | 3 | R7 | the plan, `RX` | its bytes |
| `ignores` | 1/2 | 3 | R8 | `EV noise`, `EV cut`, `RX` | its bytes |
| `frame-gap` | 1/2 | 3 | R9 | `EV keep`, `EV cutpoll`, `RX` | its bytes |
| `run-completes` | 1/2 | 1 | | `STAMP`, `END`, Renode's exit code, script marker | no |
| `lost-token` | 2 | 3 | R10 | `RX` after silence, `EV regen` | its bytes |
| `retry` | 2 | 3 | R11 | `RX`, `TX` | its bytes |
| `search` | 2 | 3 | R12 | `RX`, `TX` | its bytes |
| `new-master` | 2 | 3 | R13 | `EV join`, `RX`, `TX` | its bytes |
| `poll-rate` | 2 | 2 | R13 | `TX` tokens for you, `RX` polls | its bytes |
| `postponed` | 2 | 3 | R14 | `EV req`, `RX` | its bytes |
| `deferred` | 2 | 3 | R15 | `READ`, `TX`, `RX` | its bytes |
| `sole` | 2 | 3 | R16 | `EV killall`, `EV join`, `RX` | its bytes |

Level 1 sums to 30 points, level 2 to 53.

**Positive conditions.** A node that never transmits, and one that does nothing at all, fail every
check but `run-completes` on every seed (section 6): `turn`, `ignores` and `frame-check` need at
least one frame or answer of the node, the others a least count of the events they judge (20 tokens
used, 3 data frames, 3 reports, 2 gap events, 2 poll intervals, 2 slow requests).

**Void and FAIL.** An absent trusted event makes the run void; an absent firmware event is a FAIL.

| Check | Trusted events (absent: void) | Firmware events (absent: FAIL) |
|---|---|---|
| all | the stamps, `END`, the planned `EV` lines that are by the clock (die, join, killall) | |
| `token`, `poll-answer`, `reply`, `frame-gap` | the token, poll or request (`TX`) | its frame in time |
| `turn`, `ignores`, `frame-check`, `one-frame` | | at least one frame / answer |
| `outbox`, `sole` | the plan's reports | the data frame |
| `lost-token` | the death (`EV lost`) | the poll or token after silence |
| `retry`, `search` | `EV die` | the second token, the polls |
| `new-master`, `poll-rate` | `EV join`, tokens for you | polls, the token to the joiner |
| `postponed`, `deferred` | `EV req` with a slow point | Reply Postponed, the data |

A planned event that a model master performs with its token (requests, noise) cannot happen if the
firmware broke the ring so badly that no master runs; the model masters' own lost-token rule keeps
that from happening.

**Who could repair each level 2 fault, and why it cannot come first (D5)**

| Check | Who could repair | How the plan prevents it | Wrong firmware that proves it |
|---|---|---|---|
| `lost-token` | a model master in its own slot | all model addresses are above yours, the nearest at least 2 higher: its slot opens 20 ms after yours | `no_regen`, `slot_late`, `slot_early`, `no_slot` |
| `retry`, `search` | a model master making the token after 500 ms | the judge fails a token that nobody took and nobody resent, and each search poll's address | `successor_unwatched`, `search_skips`, `search_stops` |
| `new-master` | a model master polling the gap; the joiner making a token | model masters never poll; a joiner makes none before it had one; the joiner is in your gap only | `never_polls_new`, `answer_ignored` |
| `poll-rate` | nobody | counted on your own tokens | `polls_every_token` |
| `postponed`, `deferred` | nobody: only you hold the data | two slow requests pending at once, the requester keeping the token until both are read | `slow_without_postponed`, `one_deferred_slot`, `deferred_never` |
| `sole` | a live station | every station is dead, the joiner makes no token | `sole_stops`, `sole_never_polls` |

**Completion and the processor budget.** The stamped trusted line is `<t_us> STAMP`, the model's,
every 100 ms. Budget: 60 processor s at level 1, 135 at level 2 (three times the estimate of the
reference's most: the spike's probe used 44.6 s for 30 virtual s of a busy ring, the sole master 19 s
for 22 virtual s; step 4 measures it). The never-sleeping row is `never_sleeps`, the reference with
a spin on the receive register: at 25 processor s a virtual second (assumed, the contract's
figure) it reaches 2.4 of 8 s and 5.4 of 26 s, both under half.

**Gate items.** (a) 175..181 and 160..166 lines estimated, measured in step 3. (b) the check table
goes into `docs/SCENARIO.md`. (c) EXPECTED from section 6, two seeds a row. (d) no `__arm__` in any
patch. (e) labkit 1.2.0 or newer. (f) baseline: `build`, `run-completes`. (h) `docs/margins.json`
from reference runs; R4, R7, R13, R15 are counted limits. (i) `labkit.sandbox`, `trusted-inputs`
over `main.c`, the bus and register code, `include/`, `prj.conf`. (j) `labkit.completion`. (m) one
machine; two equal reference rows compare `bus.log`; `evidence_files: ["bus.log"]`.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each mutant is the reference with one change. "Caught" = share of seeds on which at least one check
fails; "also" = the other checks that fail in the same runs, with shares. A check not listed
passes. Shares are of seeds 1..1000; seeds 50001..51000 are given where they differ.

**Level 1 (20)**

| # | Mutant | The change | Named check: share | Caught | Also (share) | Seeds 50001.. where different |
|---:|---|---|---|---:|---|---|
| 1 | `header_span_wrong` | header check over type..length-high only | `token` 1.000 | 1.000 | frame-check:1.000 frame-gap:1.000 ignores:1.000 one-frame:1.000 outbox:1.000 poll-answer:1.000 reply:1.000 turn:1.000 |  |
| 2 | `header_start_wrong` | header check started at 0 | `token` 1.000 | 1.000 | frame-check:1.000 frame-gap:1.000 ignores:1.000 one-frame:1.000 outbox:1.000 poll-answer:1.000 reply:1.000 turn:1.000 |  |
| 3 | `data_crc_high_first` | data check sent high byte first | `frame-check` 1.000 | 1.000 |  |  |
| 4 | `length_one_byte` | length read from the low byte only | `ignores` 1.000 | 1.000 | frame-gap:0.004 outbox:0.086 turn:1.000 | frame-gap 0.005, outbox 0.101 |
| 5 | `takes_other_token` | uses a token for another station | `turn` 1.000 | 1.000 | one-frame:1.000 outbox:1.000 token:1.000 |  |
| 6 | `answers_other_requests` | answers a request for another station | `ignores` 1.000 | 1.000 | turn:1.000 |  |
| 7 | `answers_other_polls` | answers a poll for another station | `ignores` 1.000 | 1.000 | turn:1.000 |  |
| 8 | `source_zero` | source address left 0 | `frame-check` 1.000 | 1.000 |  |  |
| 9 | `two_frames` | two queued frames in one token | `one-frame` 1.000 | 1.000 |  |  |
| 10 | `token_before_data` | token passed, then the data sent | `turn` 1.000 | 1.000 | one-frame:1.000 outbox:1.000 |  |
| 11 | `answers_broadcast` | replies to a broadcast request | `ignores` 1.000 | 1.000 | turn:1.000 |  |
| 12 | `stale_value` | answers with the value read last | `reply` 1.000 | 1.000 | frame-gap:1.000 |  |
| 13 | `header_unchecked` | header check not verified | `ignores` 1.000 | 1.000 | frame-gap:0.012 outbox:0.027 poll-answer:0.001 reply:0.008 turn:1.000 | frame-gap 0.009, outbox 0.030, poll-answer 0.002, reply 0.003 |
| 14 | `data_unchecked` | data check not verified | `ignores` 1.000 | 1.000 | turn:1.000 |  |
| 15 | `no_frame_timeout` | never drops an unfinished frame | `frame-gap` 1.000 | 1.000 |  |  |
| 16 | `drop_after_5ms` | drops it after 1.5 ms | `frame-gap` 1.000 | 1.000 |  |  |
| 17 | `resync_inside_data` | restarts at a preamble inside data | `ignores` 1.000 | 1.000 | frame-gap:0.004 outbox:0.087 turn:1.000 | frame-gap 0.005, outbox 0.101 |
| 18 | `hangs_on_bad_data` | parser stuck after a wrong data check | `outbox` 1.000 | 1.000 | frame-gap:0.973 one-frame:0.568 poll-answer:0.965 reply:0.996 token:0.037 | frame-gap 0.971, one-frame 0.583, poll-answer 0.980, reply 0.995, token 0.036 |
| 19 | `sleeps_20ms` | main loop sleeps 20 ms | `token` 1.000 | 1.000 | frame-gap:1.000 poll-answer:1.000 turn:1.000 |  |
| 20 | `outbox_never` | never looks at the report queue | `outbox` 1.000 | 1.000 | one-frame:1.000 |  |

**Level 2 (20)**

| # | Mutant | The change | Named check: share | Caught | Also (share) | Seeds 50001.. where different |
|---:|---|---|---|---:|---|---|
| 21 | `no_regen` | never makes a lost token | `lost-token` 1.000 | 1.000 |  |  |
| 22 | `no_slot` | makes it at 500 ms | `lost-token` 1.000 | 1.000 |  |  |
| 23 | `slot_early` | one slot early | `lost-token` 1.000 | 1.000 |  |  |
| 24 | `slot_late` | one slot late | `lost-token` 1.000 | 1.000 |  |  |
| 25 | `successor_unwatched` | passes the token and forgets | `retry` 1.000 | 1.000 | search:1.000 |  |
| 26 | `no_retry` | searches without a second token | `retry` 1.000 | 1.000 |  |  |
| 27 | `two_retries` | sends the token three times | `retry` 1.000 | 1.000 |  |  |
| 28 | `wait_100ms` | waits 100 ms for the successor | `retry` 1.000 | 1.000 | search:1.000 sole:0.006 | sole 0.005 |
| 29 | `search_skips` | searches every second address | `search` 1.000 | 1.000 |  |  |
| 30 | `search_stops` | gives up after one silent address | `search` 1.000 | 1.000 | deferred:0.925 lost-token:1.000 outbox:0.925 poll-rate:1.000 postponed:0.925 sole:1.000 | deferred 0.927, outbox 0.927, postponed 0.927 |
| 31 | `never_polls_new` | no maintenance poll | `new-master` 1.000 | 1.000 | poll-rate:1.000 |  |
| 32 | `polls_every_token` | polls every token | `poll-rate` 1.000 | 1.000 |  |  |
| 33 | `answer_ignored` | ignores the reply to its poll | `new-master` 1.000 | 1.000 | deferred:1.000 lost-token:1.000 poll-rate:1.000 postponed:1.000 sole:1.000 token:1.000 |  |
| 34 | `token_to_silent` | gives the token to a polled station that did not answer | `search` 1.000 | 1.000 | poll-rate:1.000 sole:1.000 token:1.000 turn:1.000 |  |
| 35 | `sole_stops` | alone, stops | `sole` 1.000 | 1.000 |  |  |
| 36 | `sole_never_polls` | alone, keeps the token and never polls | `sole` 1.000 | 1.000 |  |  |
| 37 | `slow_without_postponed` | answers a slow point after 300 ms, no Reply Postponed | `postponed` 1.000 | 1.000 | deferred:1.000 ignores:0.875 turn:1.000 | ignores 0.879 |
| 38 | `deferred_never` | never sends the postponed data | `deferred` 1.000 | 1.000 |  |  |
| 39 | `deferred_without_token` | sends it when read, without the token | `deferred` 1.000 | 1.000 | ignores:0.188 turn:0.390 | ignores 0.184, turn 0.374 |
| 40 | `one_deferred_slot` | room for one postponed answer | `deferred` 1.000 | 1.000 |  |  |

**Nothing done, and never sleeping** (every seed unless a share is given; `pass` means on every seed)

| Level 1 | frame-check | turn | token | one-frame | poll-answer | reply | outbox | ignores | frame-gap | run-completes |
|---|---|---|---|---|---|---|---|---|---|---|
| `silent` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass |
| `dead` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass |
| `never_sleeps` | pass | pass | pass | FAIL | pass | 0.002 | FAIL | pass | pass | FAIL |

| Level 2 | frame-check | turn | token | one-frame | poll-answer | reply | outbox | ignores | frame-gap | run-completes | lost-token | retry | search | new-master | poll-rate | postponed | deferred | sole |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `silent` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| `dead` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL |
| `never_sleeps` | pass | pass | pass | pass | pass | pass | FAIL | pass | pass | FAIL | FAIL | 0.241 | pass | 0.013 | 0.011 | pass | 0.586 | FAIL |

`run-completes` passes for a silent or dead node: the model's run ends whatever the firmware does. `never_sleeps` is the
host model's truncation at the budget; the checks after the cut fail for want of events.

**Accepted alternatives** (share of seeds that pass every check, seeds 1.. / 50001..)

| Alternative | Differs from the reference in | L1 | L2 |
|---|---|---|---|
| `reference` |  | 1.000 / 1.000 | 1.000 / 1.000 |
| `relative_waits` | silence timer as a relative timeout | 1.000 / 1.000 | 1.000 / 1.000 |
| `poller_1ms` | bytes taken by a 1 ms poll | 1.000 / 1.000 | 1.000 / 1.000 |
| `waits_10ms` | acts 10 ms after each frame | 1.000 / 1.000 | 1.000 / 1.000 |
| `drop_25ms` | drops a cut frame after 25 ms | 1.000 / 1.000 | - |
| `drop_90ms` | after 90 ms | 1.000 / 1.000 | - |
| `cycle_compare` | waits end on the cycle counter | - | 1.000 / 1.000 |
| `wait_20ms` | successor wait 20 ms | - | 1.000 / 1.000 |
| `postpones_all` | every request postponed | - | 1.000 / 1.000 |
| `polls_every_25` | polls every 25 tokens | - | 1.000 / 1.000 |
| `gap_descending` | polls the gap downwards | - | 1.000 / 1.000 |
| `sole_polls_300ms` | alone, one poll each 300 ms | - | 1.000 / 1.000 |
| `sole_polls_40ms` | alone, one each 40 ms | - | 1.000 / 1.000 |
| `regen_by_token` | lost token remade by a token to the known successor | - | 1.000 / 1.000 |

    seeds 1..1000      SUMMARY level 1: reference pass 1000/1000, mutants caught on every seed 20/20, alternatives passing every seed 5/5, void 0
    seeds 50001..51000 SUMMARY level 1: reference pass 1000/1000, mutants caught on every seed 20/20, alternatives passing every seed 5/5, void 0
    seeds 1..1000      SUMMARY level 2: reference pass 1000/1000, mutants caught on every seed 20/20, alternatives passing every seed 11/11, void 0
    seeds 50001..51000 SUMMARY level 2: reference pass 1000/1000, mutants caught on every seed 20/20, alternatives passing every seed 11/11, void 0

The host cases of `tk_rx_byte` and the builders use only frames a correct station produces or
rejects, with gaps of 12 ms and 130 ms, so no case pins the drop time, the wait method or a poll
order.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/tk_io.c`, `include/turnkeeper.h`,
`prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/tk_frame.c`, `src/turnkeeper.c`.

```c
#define TK_MAX_MASTER   15
#define TK_MAX_DATA     16
#define TK_SLOW_POINT   0x80
enum { TK_TOKEN = 0, TK_POLL = 1, TK_POLL_REPLY = 2, TK_REQUEST = 5, TK_DATA = 6, TK_POSTPONED = 7 };
#define TK_OP_READ      0x01
#define TK_OP_REPLY     0x81

struct tk_byte  { uint8_t byte; uint32_t t_us; };                 /* t_us: when the ISR took it */
struct tk_frame { uint8_t type, dst, src; uint16_t len; uint8_t data[TK_MAX_DATA]; };
struct tk_rx    { uint8_t buf[TK_MAX_DATA + 10]; uint16_t have, skip; uint32_t last_us; }; /* zeroed = empty */
struct tk_msg   { uint8_t dst, len; uint8_t data[8]; };

/* given (tk_io.c). The receive interrupt is the harness's and only queues the bytes. */
bool     tk_bus_get(struct tk_byte *b, k_timeout_t wait);  /* K_NO_WAIT and a 1 ms poll are allowed */
void     tk_bus_send(const uint8_t *p, size_t n);          /* returns when the bytes are handed over */
uint32_t tk_now_us(void);
uint8_t  tk_address(void);
uint8_t  tk_successor(void);                               /* the ring at the start */
int16_t  tk_point_read(uint8_t point);                     /* sleeps about 300 ms for slow points */
bool     tk_outbox_get(struct tk_msg *m);                  /* false: nothing queued */

/* tk_frame.c, the student's (pure, in the host suite) */
uint8_t  tk_header_crc(const uint8_t *p, size_t n);
uint16_t tk_data_crc(const uint8_t *p, size_t n);
size_t   tk_frame_build(uint8_t *out, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len);
bool     tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out);
uint8_t  tk_next_address(uint8_t a, uint8_t self);        /* L2 */
uint32_t tk_slot_us(uint8_t self);                        /* L2 */

/* turnkeeper.c, the student's */
void     tk_run(void);                                     /* called by main in a thread of its own */
```

The check values are the functions' returns before the inversion (start value in, no final
inversion). Worked examples, printed by `bus.py`:

| Function | Examples |
|---|---|
| `tk_header_crc` (shown inverted, as on the bus) | `00 05 03 00 00` -> `fa`; `01 03 08 00 00` -> `28`; `05 03 08 00 03` -> `37` |
| `tk_data_crc` (on the bus: inverted, low first) | `01 12 07` -> `8e 4e`; `81 12 07 0b ea` -> `48 94`; `10 2a 01` -> `93 8c` |
| `tk_frame_build` | token 3->5 `55 ff 00 05 03 00 00 fa`; poll 8->3 `55 ff 01 03 08 00 00 28`; request 8->3, point `0x12`, tag 7 `55 ff 05 03 08 00 03 37 01 12 07 8e 4e` |
| `tk_rx_byte` | that request byte by byte -> type 5, dst 3, src 8, data `01 12 07`; its last byte changed -> nothing; 130 ms of silence after byte 5 -> nothing |
| `tk_next_address` (self 3) | 4 -> 5; 15 -> 0; 2 -> 4 |
| `tk_slot_us` | 2 -> 520000; 3 -> 530000; 4 -> 540000 |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | 8 s (L1), 26 s (L2) | section 4 |
| Renode wall | about 8 s (L1), 20 s (L2) | bn01: 30 s busy ring 23 s; bn02 P3: 22 s mostly alone 9.5 to 10.6 s |
| Whole evaluation | about 30 s (L1), 45 s (L2): build 16 to 26 s, host suite 3 s, Renode, validator under 1 s | estimate |
| Memory | Renode 0.8 to 1.0 GB, pod peak about 1.1 GB | bn02-p1 |
| Host study | 1000 seeds, both levels, all variants: about 30 min on two processes | `bus.py` |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `BusPeer.cs` (stations, plan, lines, registers), `tk_io.c`, `main.c`, a smoke firmware, the measurements of section 9 | every assumed constant has a number and a run id; the model's log of the smoke firmware is judged by `bus.evaluate` |
| 2 | plan from `bus.draw`, validator from `bus.evaluate`, host suite | 1000 seeds in range; the C# log of a run judged as here; a truncated log is void |
| 3 | reference for both levels in C | R1 to R16 on 40 seeds, margins at least 25 %, typed lines counted |
| 4 | image, starters, statement, hints, `scenario.yaml`, docs, budget | reference passes; starter passes its baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured** (constants of `bus.py`)

| Constant | Value | Run |
|---|---|---|
| harness tick; wait lands: absolute sleep and `k_timer` early by up to 0.5 ms, relative late by up to 0.5 ms | 500 us | bn02-p1 `p1` |
| last model byte to the firmware's first byte, event driven | 16 us | bn01-q2a |
| eight firmware bytes | within 2 to 8 us | bn01-q1a |
| model byte to the receive ISR | 2 us | bn01-q1a |
| a cut frame is visible to the judge both ways | 45 and 95 ms limits against 30..200 ms gaps | bn02-p1 `p2` |
| sole master: token at 550 ms, 31 polls in 0.75 s | | bn02-p1 `p3a`, `p3b` |

**Assumed, step 1 measures, before any limit is final**

| What | In the model | Measurement |
|---|---|---|
| a model byte | 260 us | the C# model's own stamps |
| queue hand-off in `tk_io.c` (ISR to a woken thread) and `tk_now_us` | 0 added | 1000 polls: model's last byte to first firmware byte |
| time to hand over a 21-byte frame | 1 us a byte | the same frames |
| `tk_point_read` of a slow point | 300.0 ms, the value read at its end | 100 reads; `READ` line against the request |
| the outbox register read at each token | no cost | instructions per token |
| processor seconds of a reference run; of a spinning firmware a virtual second | budgets 60 / 135 s; 25 s | the reference and `never_sleeps` on the image |
| wall of an evaluation | section 8 | 10 runs a level |
| model masters' think time | 3..6 ms | a choice; check the ring's rate (tokens a second) that R7, R13, R15's counts rest on |
| 300-byte frames and the frame inside them | parsed as here | one run, the smoke firmware's count of frames |

**The first risk, as a question:** *do the C# masters keep the same ring as `bus.py` around a
firmware that is a few milliseconds wrong, so that each wrong firmware fails its own row and not a
cascade that depends on the draw?* The model's recovery rules (who passes over whom, who makes a
token when) are where the two can differ, and section 6 rests on them. Measurement: step 1 builds
the spike's probe with switches for `slot_late`, `no_retry`, `two_frames`, `successor_unwatched`
and `search_skips`, flies each on 5 seeds against `BusPeer.cs`, and compares the failed check sets
with `bus.py`'s on the same plans. It serves if every named check fails on every seed and no other
check appears that section 6 does not list.

**Second risk:** size. Level 1 is at the 180-line mark; level 2 carries eight checks, and one fault
(a search that stops, an answer to a poll ignored) fails six of them at once. A persona pilot shows
whether the statement must say which check to read first.

**Not observable on the twin:** collisions, byte times of the firmware's bytes, turnaround, frame
gaps between its bytes, driver enable, sub-byte noise, auto-baud. Overlap with a model frame is
logged (`busy`) by the spike's model and counts as out of turn.

## Margins

Worst value over 1000 seeds a base (`bus.py`), reference and then the worst accepted alternative. Times in
microseconds. The slot's margin is of the slot's 10 ms; the others of the limit.

| L | Quantity | Limit | Reference 1.. / 50001.. | Margin | Class | Worst alternative | Its margin |
|---:|---|---:|---:|---:|---|---|---:|
| 1 | first byte after a token or poll, us | 15000 | 16 / 16 | 99.9% | quantised (tick) | 10016 `waits_10ms` | 33.2% |
| 1 | reply or Reply Postponed, us | 250000 | 16 / 16 | 100.0% | fixed by construction | 10016 `waits_10ms` | 96.0% |
| 1 | tokens a report waited | 6 | 2 / 2 | 66.7% | counted | 2 `waits_10ms` | 66.7% |
| 2 | first byte after a token or poll, us | 15000 | 16 / 16 | 99.9% | quantised (tick) | 10016 `waits_10ms` | 33.2% |
| 2 | reply or Reply Postponed, us | 250000 | 16 / 16 | 100.0% | fixed by construction | 10016 `waits_10ms` | 96.0% |
| 2 | token sent again, least us | 18000 | 25494 / 25494 | 41.6% | quantised (tick) | 19494 `wait_20ms` | 8.3% |
| 2 | token sent again, most us | 42000 | 25993 / 25993 | 38.1% | quantised (tick) | 30493 `relative_waits` | 27.4% |
| 2 | search poll, least us | 18000 | 25993 / 25993 | 44.4% | quantised (tick) | 19993 `wait_20ms` | 11.1% |
| 2 | search poll, most us | 42000 | 25993 / 25993 | 38.1% | quantised (tick) | 30493 `relative_waits` | 27.4% |
| 2 | from the slot start, early us | -4000 | -496 / -496 | 35.0% | quantised (tick) | -496 `waits_10ms` | 35.0% |
| 2 | from the slot start, late us | 6000 | 0 / 0 | 60.0% | quantised (tick) | 500 `relative_waits` | 55.0% |
| 2 | tokens between polls, least | 16 | 50 / 50 | 212.5% | counted | 25 `polls_every_25` | 56.2% |
| 2 | tokens between polls, most | 70 | 50 / 50 | 28.6% | counted | 50 `relative_waits` | 28.6% |
| 2 | tokens to a new master | 300 | 200 / 200 | 33.3% | counted | 200 `cycle_compare` | 33.3% |
| 2 | new master when alone, us | 7000000 | 3087166 / 3087412 | 55.9% | varies with the draw | 4893408 `sole_polls_300ms` | 30.1% |
| 2 | report when alone, us | 600000 | 45897 / 45933 | 92.3% | varies with the draw | 50993 `relative_waits` | 91.5% |
| 2 | tokens a report waited | 6 | 4 / 4 | 33.3% | counted | 4 `relative_waits` | 33.3% |
| 2 | tokens ready data waited | 4 | 2 / 2 | 50.0% | counted | 2 `relative_waits` | 50.0% |

The frame abort time is the firmware's, between the two drawn gaps: it must be over 12 ms and under 130 ms.
The reference's 60 ms is 400 % over the one and 54 % under the other; 25 ms is 108 % over 12, 90 ms 31 % under 130,
the spike's 95 ms 27 % under 130.

## Decisions bent

1. **D3, "every run has requests of both kinds for this node".** Level 1 draws only fast points:
   Reply Postponed is level 2's (D4). Both kinds are in every level 2 run.
2. **D4, "use and pass the token".** A request-only station has nothing to send with its token, so
   the harness queues reports (`tk_outbox_get`). Without them "one data frame a token" and "data
   only with the token" cannot fail at level 1.
3. **D2, addresses.** Highest master address 15, not the spike's 31 (facts allow up to 127): a full
   round when alone takes half as long (bn02 P3) and the run is 26 s.
4. **D2, numbers added by this spec:** a cut frame is dropped after 60 ms (bn02 P2); alone, poll at
   least every 300 ms.
5. **D7, "which address is polled next".** Free for the maintenance polls only; the search order
   after a dead successor is fixed (R12), since it defines the ring and a check must be able to say
   a station was skipped.
6. **D8, "the lost token made at once without the slot"** is caught by the lower edge of the slot
   window, which needs the node's address to be at least 2 (drawn 2..4).
7. **Counted limits** (R7, R13, R15) were set from the reference's own worst count plus room, not
   from a standard's number; step 1's token rate is what they rest on.
