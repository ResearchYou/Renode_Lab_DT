# Tickless: an event-driven firmware that sleeps (design spec)

Branch `dev/tickless-spec`; scenario branch when built `stm32f4/tickless` (name proposals in
`../NEW-SCENARIOS.md`); candidate C1 of `../CANDIDATES-S3.md`. Status: spec. One STM32F4 machine,
one trusted C# peer (`MeterPeer.cs`, built in step 1; the spike's `TicklessProbe.cs` is its seed).
Host model [`meter.py`](meter.py), tests [`test_meter.py`](test_meter.py), C sketch for the line
count [`sketch_meter.c`](sketch_meter.c). Numbers are from `python meter.py --runs 1000 --jobs 2`
(seeds 1..1000) and `--first 50001`; "spike" is `../../spikes/tickless-probe/README.md` (runs
`sk01*`). Build step 1 flew the peer and a smoke firmware and measured the costs (runs `qt01-*`,
`docs/TRUSTED.md` on the scenario branch `quiettick/scenario`); no reference, no level 2 draw and no
mutant patch has run yet.

The design is fixed by the task brief D1 to D10. What was bent is listed at the end.

> **28 Dec 15:25, after qt07 (reviewer).** Level 2's second subject is built and of record: `quiettick/scenario`
> `a17ed6cd`, images `qt07d-l1` / `qt07d-l2` from the one commit `c8af3dd2`. Rerun by me: 124 tests pass; the matrix
> compare on its runs prints `mismatch=0 OK` at level 1 (19 wrong rows) and level 2 (41 wrong rows, 10 solutions);
> the hub's gate passes every item but (g) (no persona round yet); the statement holds no recipe of the pad and no
> figure of the clock's drift; the surfaces of both images are extracted, level 1's is identical to `qt04-l1`'s.
> Not rerun: any pod. Decisions: (9) the processor budget is 50 s at both levels (three times the reference's most
> asked for more than 40 s at level 1: 13.5 s on one build; the level's files did not change); four image
> generations were built for it, `qt07d` is the one of record; (10) seven level 2 rows failed other checks on the
> twin than the model predicted (none survived): EXPECTED is corrected with the cause in each row's note and the
> model is not, since it is in the images. Owed to the model (SPEC-DELTA-qt07 row 35): a wake about every 1 ms
> loses the tickless grid (reads up to 2.7 ms late), a restarted grid timer overwrites the deferred timer, a 100 ms
> sleep loop costs 17 087 instructions a second, not 19 464 (it is 5 % under the limit of 18 000 and is caught by
> four other checks); (11) persona rounds: `qt07d-l2` with 120 minutes, then `qt07d-l1` with 150, chain `day28i`.
>
> **28 Dec 12:15, after qt06 (reviewer).** The deferred answer is built and flown on the trial image `qt06-l2`
> (`quiettick/scenario` `379b3f4d`; image from `4f66de99`). Rerun by me: 119 tests pass, 4 marked as owed to qt07;
> `judge.py` on the pods' logs: the reference passes 20 of 20 seeds, the three alternatives pass at seeds 1 and 2, a
> pad of zero fails `deferred-deadline` only (214 us early), the poller fails `idle-cost` and `deferred-deadline`,
> the starter fails the model's six checks. Not rerun: any pod. The tree's `docs/SPEC-DELTA-qt06.md` holds where this
> file differs. What the twin said to decision (4): an absolute timer's answer leaves 20 to 23 us after its tick
> begins (the model said 35; corrected), a relative timeout answers 284 to 286 us after `t` and never before it, and
> a 1 ms poller costs 17 200 to 20 300 instructions a second, on both sides of the limit of 18 000: `defer_poll_1ms`
> is caught on every seed by `deferred-deadline` (2.5 to 3.5 ms after `t`) and by `idle-cost` on about half.
> Typed lines: reference 70, the relative design 67, so decision (3)'s short way is not shorter. The smallest margin
> of level 2's reference is 50.6 % (deferred answer 790 us of 1600 us). Decided: (7) `defer_poll_1ms`'s row names
> `deferred-deadline` as always and `idle-cost` as sometimes; no limit moves for it; (8) qt07 builds the images
> `qt07-l1/-l2` from one commit (level 1's files unchanged), rebases level 2's rows, writes the statement as
> decision (2) says, and takes the gate; the persona rounds follow on both levels.
>
> **28 Dec 11:26, after qt05 (reviewer).** Level 2 gets a second subject. The first persona round (`qt04-l2`) passed
> six of six on the first run in 3 to 12 persona minutes with 10 to 26 typed lines, which is section 9's second risk.
> qt05 compared three candidates on the host model; the record is [`L2-SUBJECT.md`](L2-SUBJECT.md), the model copy
> and study outputs are under [`l2/`](l2/). Rerun by me: its tests (44 pass) and the study at 40 seeds on bases 1 and
> 50001 (both references pass every seed; every wrong row caught on every seed; the level 2 reference's smallest new
> margin 49.8 %, deferred answer 803 us of 1600 us). Not flown: nothing; every verdict is the host model's. Decided:
> (1) the subject is the deferred answer: requirement R14, check `deferred-deadline` (weight 3, level 2 total 28): a
> request with command 3 carries `t` in ms and its answer's first byte lies in `[tr + t, tr + t + 1600 us]`; the early
> side is exact. `answer-deadline` does not judge command 3. Level 1 does not change in any file;
> (2) the statement states the facts of the clock (the tick is 500 us; a request's last byte falls anywhere inside a
> tick; a timeout to tick N fires when tick N begins) and the window. It does NOT give the pad as a recipe and does
> not quote the drift or the wake cost: that an absolute timeout computed from the tick of parsing fires up to a tick
> before `t` is what the first run shows (200 us early on every seed, by the draw's phase of 250 us). The recipe is
> hint 3. This bends section 5 of `L2-SUBJECT.md`;
> (3) a delay relative to the parse (one delayable work item or timer per pending answer) is a correct design: the
> model's `defer_one_tick_pad` is its timing. It is flown in C as an accepted alternative in the first build step and
> its typed lines are recorded: it is the short way through the level, and whether the level is then a level is
> decided by the next persona round, not by the sketch's 78 lines;
> (4) three facts are measured on the twin before the limits are called settled: a `k_timer` to an absolute tick in
> tickless (how early, how late), a relative timeout's added tick, and the instructions a second of a firmware that
> polls with `k_msleep(1)` while an answer is pending (the model's 29 566 a second is an estimate);
> (5) built on `quiettick/scenario` from `8fe434aa` in two tasks: qt06 (model, plan, validator, pure functions and
> host suite, starter, reference, alternatives, the three facts) and qt07 (wrong rows, statements, hints, images,
> rows, margins, the gate). The images `qt04-l1/-l2` stay of record until qt07 is accepted;
> (6) the reading order of `L2-SUBJECT.md` section 4 holds, with its ten older rows where it cannot.
>
> **27 Dec, after qt02 (reviewer).** Build steps 2 and 3 are done on `quiettick/scenario` (`dfa90bb9`): the model
> lives in the tree, `judge.py` reads a flown run, both references pass 40 of 40 seeds (smallest margin 48.6 %,
> level 1 idle; rerun by me from the pods' outputs). Where this file and the tree's `docs/SPEC-DELTA-qt02.md` differ,
> the delta holds; its eleven rows are not yet written into the sections below. Decided from it:
> (1) a `k_timer` restarted with a relative period from the woken thread is an accepted alternative, not the
> `relative_sleep` mutant (the kernel takes the added tick off; every check passes);
> (2) the question of section 9 is answered no: Renode reports an empty `for (;;);` as waiting for an interrupt
> (199 of 300 samples, as a sleeping ticking firmware), so neither the instruction count nor the waiting state sees
> a `main` parked in one. The statement says so (section 1's paragraph) and the instructor notes carry it;
> (3) typed lines measured: 92 at level 1, 9 at level 2. Nine lines may be too little for a level. Step 4 (qt03)
> measures three "inherited firmware" traits that pass level 1 and waste at level 2; whether level 2's starter
> becomes such a firmware is decided from that table, before the first persona round;
> (4) one level 2 read came a whole tick late (550 us of 2000 allowed, seed 8) with no event near it; unexplained,
> qt03 looks at it from the logs.

## 1. Story, goals, what the student writes

A gas-meter logger on a lamp post (STM32F4 Discovery, Zephyr 4.4.1) counts meter pulses, reads a
temperature on a fixed period and answers a concentrator only when asked. It runs months on one
battery, so what matters is what it does when there is nothing to do.

Learning goals:
1. several wake sources (an interrupt line, a serial line, a timer) served by threads that block;
2. why polling costs, even with a sleep in the loop, and what the kernel's periodic tick costs;
3. a periodic action on an absolute grid (a relative sleep drifts one tick a period, spike Q4);
4. counting events that arrive together or while they are being read;
5. waking without losing a wake-up: primitives that remember a signal against a flag and a sleep;
6. tickless operation and a period changed in flight without losing a measurement (level 2);
7. keeping the cost of work in proportion to the events (level 2).

The harness owns `main.c`, the peer and board access code, `include/` and `prj.conf`. The student
writes the pure functions (`src/meter_pure.c`, host suite), one application file (`src/app.c`) and,
from level 2, one configuration line (`app.conf`, section 7). A red host suite ends the run before
Renode.

Typed lines, counted from `sketch_meter.c` (C written for the count only, never compiled;
non-blank, non-comment lines). TimeCage's and UndaVerde's first estimates were 16 % low once real C
existed, so 20 % is added.

| File | L1 (from empty) | L2 adds (from the L1 reference) | Content |
|---|---:|---:|---|
| `src/meter_pure.c` | 46 | 5 | check value, request parse, answer build, grid; L2 grid change |
| `src/app.c` | 64 | 4, and 2 changed | interrupt callbacks, one thread, `k_poll`, `k_timer`; L2 the command |
| `app.conf` | 0 | 1 | tickless |
| counted | **110** | **12** | |
| with 20 % | **132** | **15** | every level is under 250; L1 less with the starter's given signatures |

**What the twin cannot see** (drafted sentence for the statement): "The bench does not count an
empty loop that jumps to itself: a firmware that works from its interrupts and leaves `main` in
`for (;;);` looks asleep here at level 1. On a real board that loop keeps the processor awake all
the time and empties the battery far sooner, so a thread with nothing to do must
block."

## 2. Topology and the model

```
  concentrator link: USART2  <------------------------->  MeterPeer.cs
  STM32F4 (given main.c, access code; student app.c)  <-- registers, nvic@62 -->  writes peer.log
  console: UART4 (not graded)
```

One machine, 30 virtual s a run at each level (D1); rule 12 does not apply because there is one
machine. The model's input line arrives on an NVIC line of its own (`nvic@62`), not on a GPIO pin
(rule 13). The peer publishes, sends and records; it never shows the seed.

| Register | Dir | Content |
|---|---|---|
| `PERIOD_MS` | R | the measurement period, published at boot |
| `START` | W | the firmware is ready; the grid origin is two ticks after this write (the given `meter_start()` waits for a tick edge and then writes, so the write lies on the tick) |
| `PULSES` | R | pulses since the last read; reading clears it and lowers the line |
| `TEMP` | R | temperature in 0.01 C; each read takes the next drawn value |

**The pulse register carries a count.** The line is high while the count is not zero. A read is one
bus access: an edge before it is in the returned value, an edge after it raises the line again, so
none is lost and none counted twice if the firmware adds what it read. The register saturates at
15 (the peer logs `OVF`), so a firmware that reads it only when asked loses pulses. The spike saw a
second read that returned 0 after every edge (a level line, masked in the ISR, stayed pending in the
NVIC, sk01-rest): adding the value makes that read harmless, counting reads does not.

**Request and answer.** The peer sends the 7 bytes of a request 87 us apart (115200 baud), so a
request has a last byte and an answer before it is visible. The given access code calls the
student's callback for each received byte and each pulse interrupt, in interrupt context.

| Frame | Bytes (little-endian) |
|---|---|
| request, 7 | `7E`, cmd (1 read, 2 set period), arg u16 (ms), nonce u16, CRC-8 over the six before |
| answer, 11 | `7F`, cmd, nonce u16, pulses u32 (since boot), temperature i16, CRC-8 over the ten before |

CRC-8 is polynomial `0x07`, initial value 0, not reflected (`crc8("123456789") = 0xF4`).

**Log lines** (`peer.log`, `<t_us> <kind> ...`):

| Line | Written when | Whose event |
|---|---|---|
| `MODEL tickless 1 level=L period_ms=P` | reset | trusted |
| `REQ i= k= b=` | the peer sends a byte | trusted |
| `EDGE` | the peer raises a pulse | trusted |
| `SAMPLE instr=` | every 100 ms: instructions the CPU has executed | trusted |
| `WIN n open/close instr=` | edges of a quiet window the peer chose | trusted |
| `BWIN n open/close instr= edges=` | edges of a burst window (level 2 reads them) | trusted |
| `CUT instr= cap= reason=` | the cap of section 5 | trusted, firmware-caused |
| `END` | the peer's 30 s timer | trusted |
| `PERRD`, `START`, `PRD n=`, `TEMPRD v=`, `ANS b=`, `OVF` | a register access or a received frame | firmware |

Every register access is logged, with the CPU time synced before the stamp.

**What the instruction count is.** It is a proxy for the time the processor was awake. It is not a
current and not a battery life: a sleeping core here costs nothing whether it would be in Sleep or
in Stop on a board, peripherals draw nothing, and Renode counts 100 instructions a microsecond with
no flash wait states. The statement says so in these words. USART2 bus accesses are logged and are
the weaker second measure (a poller of a RAM flag makes none, spike); no check reads them.

## 3. Interface and requirements

Build: the harness's `prj.conf` sets `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`,
`CONFIG_TICKLESS_KERNEL=n` and the console on UART4; no `CONFIG_ASSERT`. The student's `app.conf`
is appended at build (both levels accept it; only the one option of section 7).

Obligatory: take the period from the register; read the temperature only on the grid; answer only
a complete request. Free (D8): how wake sources reach the application (semaphores, `k_event`, a
message queue, `k_poll`, a work queue, answering in the interrupt), how the grid is kept
(`k_timer`, an absolute sleep, a one-shot computed each time), ticking or tickless at level 1.

| # | L | Requirement | Limit | Source of the number | Margin (class) |
|---|---|---|---|---|---|
| R1 | 1 | Every request is answered exactly once with the right bytes (nonce, check value), never before its last byte, and nothing else is sent | exact | the frames of section 2 | counted |
| R2 | 1 | The first answer byte follows the request's last byte within 2000 us | 2000 us | 4 ticks. The smoke firmware answers in 21 us (qt01-cost2); the limit is set by the designs next to it (below), far above the 25 % rule | 99.0 % (fixed by construction) |
| R3 | 1 | The pulse count of an answer is every pulse up to the request (one raised in the last 20 us may be left out) and at most every pulse up to the answer | exact | section 2; 20 us covers the spike's 4.45 us edge latency | counted |
| R4 | 1 | The temperature of an answer is the last one read (one read between request and answer may be used) | exact | | counted |
| R5 | 1 | The temperature is read exactly once for each grid instant `t0 + n * period`, from 600 us before to 2000 us after it, and at no other time | -600 / +2000 us | early: the ticking kernel clock runs 10 000 to 10 215 ppb fast (tc02, qt01), 300 us in 30 s; late: a relative sleep loses a tick (500 us) a period (sk01 Q4) and is out after four periods. The given `meter_start()` waits for a tick edge, so no part of a tick is added to the drift | 50.9 % early, 99.5 % late (L1) |
| R6 | 1 | Over the quiet windows together the CPU executes at most 600 000 instructions a second, while the firmware answers at least 90 % of the requests and makes at least half the reads | 600 000/s | a ticking idle kernel costs 306 000/s with the grid timer (qt01-main1), a `k_msleep(1)` poller 877 000/s (sk01) | 48.7 % (varies with the draw: the reads inside the windows) |
| R7 | 1 | The firmware never executes more than 2 000 000 instructions in 100 ms | 2 000 000 | a `k_yield` or flag spinner executes 10 000 000 (qt01-probe1, qt01-fix1) | 97.7 % (varies) |
| R8 | 2 | As R6 with 18 000 instructions a second | 18 000/s | between a 50 ms timer (9780/s alone, qt01-main1; with the reads at most 11 817) and a 20 ms timer (24 450/s) | 75.8 % (varies) |
| R9 | 2 | A burst of pulses costs at most 5000 instructions a pulse beyond the firmware's own idle rate, and nine tenths of its pulses are read during it | 5000 | between a deferred pulse with a long print (3899) and work that grows with history (6479 at least); measured costs, the history cost assumed | 93.7 % (varies) |
| R10 | 2 | A request during a burst of pulses is answered within R2 | 2000 us | as R2 | as R2 |
| R11 | 2 | After the period command the next instant of the old grid is read, then every new period from it; no instant lost, doubled or added; the command is answered | as R5 | | 95.9 % (quantised) |
| R12 | 2 | A request at a drawn instant inside a quiet stretch of several seconds is answered within R2 | 2000 us | as R2 | as R2 |
| R13 | 1/2 | `app.conf` holds nothing but `CONFIG_TICKLESS_KERNEL=y` or `=n` | allow-list | section 7 | exact |

**Where the designs next to each limit land** (the study's "near a limit" rows; host model, costs as
in section 9, seeds 1..1000 and 50001..51000; in brackets the distance in per cent of the limit)

| Limit | Accepted, nearest | Rejected, nearest | A design on the line |
|---|---|---|---|
| R2, 2000 us | a flag looked at every 1 ms: 1.5 ms (25 % under; it fails R6) | every 2 ms: 2.5 ms (26 % over), fails R2 on 99.8 % of seeds and R6 on all | none |
| R5, -600 / +2000 us | the reference: 294 us early (51 %); a one-shot computed to the next point: 517 to 589 us late (70 %) | a relative sleep: past 2000 us from the fifth period on | none with the given start (without its wait: 600 us and more early, fails 34 to 35 % of level 1 seeds) |
| R6, 600 000/s | a 10 ms housekeeping timer: 351 000 (41 % under) | a flag looked at every 2 ms: 779 000 (30 % over) | a `k_msleep(5)` poll, 523 000 (13 % under): it fails R2 by 2.76 times, so the run's verdict does not hang on R6 |
| R8, 18 000/s | a 100 ms timer: 7875 to 9387 (48 % under); a 50 ms timer: 10 305 to 11 817 (34 % under) | a 20 ms timer: 24 975 to 26 487 (39 % over); `main` parked in an empty loop: 30 800 and the work (71 % over) | none |
| R9, 5000 | a work item a pulse and a 20 byte `printk`: 2207 (56 % under); with 40 bytes: 3053 (39 %) | work that grows with history: 6479 to 9609 (30 % over) | a work item a pulse and a 60 byte `printk`: 3681 to 3899 (22 % under). Named: **accepted** |
| R7, 2 000 000 | a `k_msleep(1)` poller: about 120 000 | a spinner: 10 000 000; `irq_lock` over `k_busy_wait(1 ms)` after each pulse (cut on 99.7 % of level 1 seeds or more) | a busy wait of 20 ms at boot; the statement says not to busy-wait |

The six idle rates behind R8 (tickless, one `k_timer`, qt01-main1, instructions a second): none 2326,
1000 ms 2949, 100 ms 7350, 50 ms 9780, 20 ms 24 450, 10 ms 48 900. The reference's temperature reads
add 1665 each, 833 to 2081 a second.

**Lost wake-ups (D6).** `k_sem_take`, `k_msgq_get`, `k_poll` on a semaphore, queue or signal and
`k_event_wait` with `reset=false` remember what was posted before the wait, so a design built on
them cannot lose a wake-up. A flag followed by `k_sleep` can: the request waits for the sleep to
end. `k_wakeup` before the sleep has begun is lost, and `k_event_wait` with `reset=true` wipes
events posted before the call. The flag design is graded (R12); the last two are only as visible
as their narrow windows and are left to the statement.

**Level 1 and the tick.** At level 1 both settings pass. The level 2 starter is the level 1
reference; its idle rate is 308 000/s, so R8 cannot be met without turning tickless on.

## 4. Stimulus

`TL_SEED` draws; the firmware never sees it. One run of 30 virtual s; each level has its own draw.

| Draw | Range |
|---|---|
| period | 800..2000 ms in steps of 100, never 1000 (what a source hard-codes) |
| L2 new period | the same set, at least 300 ms away, never a divisor of the old one (else a grid kept on the old origin looks right) |
| when `meter_start()` is called | model only: 106..2106 us, so every phase of a tick; the grid does not move (`test_meter.py`) |
| nonces | distinct, 16 bit |
| temperatures | -30.00..50.00 C, consecutive values differ |
| six cycles of about 4.85 s | each as below |
| quiet stretch | 2.6..3.3 s with one request at 30..70 % of it: the stretch a naive design sleeps through |
| burst | every other cycle 22..40 pulses and no request (more than the register holds), else 18..36 and one request within 3 us of a pulse; gaps 0.3..7 ms, four extra pairs 0.8..2.5 us apart |
| singles | 2..4 pulses 60..220 ms apart |
| request burst | 2..4 requests 3..9 ms apart |
| last request | at 29.7 s, after the last pulse: the final count is exact |
| L2 command | in a quiet stretch of the third cycle or later (10..18 s), at least 30 ms from the old grid, 100 ms from the stretch's request, and at an instant where neither a grid started at the command nor the new period on the old origin meets the right grid |
| windows | the quiet stretch before and after its request, 2 ms from it and 20 ms from the stretch's ends, those of at least 0.7 s; no pulse or request byte inside |

A run holds 172 to 255 pulses, 22 to 35 requests, 11 or 12 quiet windows of 14 to 19 s together,
15 to 38 temperature reads and about 1000 log lines.

## 5. Levels, checks and evidence

The validator reads `peer.log` and the plan only. The firmware cannot write the log; it controls
which registers it accesses, when it runs and what bytes it sends. The console is not graded.

| Check | L | W | Requirements | Line kinds read | Participant can write? |
|---|---|---:|---|---|---|
| `build` | 1/2 | 1 | R13 | compiler, `app.conf` | no |
| `host-tests` | 1/2 | 1 | pure functions | host suite raw values (`labkit.hostjudge`) | weight 1, in-process forgeable |
| `answers` | 1/2 | 3 | R1 | `REQ`, `ANS` | the bytes only |
| `answer-deadline` | 1/2 | 2 | R2, R10, R12 | `REQ`, `ANS` | no (model time) |
| `pulse-count` | 1/2 | 3 | R3 | `EDGE`, `REQ`, `ANS` | the number only |
| `temp-value` | 1/2 | 2 | R4 | `TEMPRD`, `ANS` | the number only |
| `temp-grid` | 1/2 | 3 | R5 (L2: the old grid) | `START`, `TEMPRD` | only by reading in time |
| `idle-cost` | 1/2 | 4 | R6 or R8, R7 | `WIN`, `CUT`, `ANS`, `TEMPRD` | no (CPU counter) |
| `pulse-cost` | 2 | 2 | R9 | `BWIN`, `WIN`, `PRD` | no |
| `period-change` | 2 | 3 | R11 | `START`, `REQ`, `TEMPRD`, `ANS` | only by reading in time |
| `run-completes` | 1/2 | 1 | | `SAMPLE`, `END`, Renode's exit code, script marker | no |

Level 1 sums to 20 points, level 2 to 25.

**Positive conditions.** `idle-cost` fails a firmware that is asleep and not working (under 90 % of
the requests answered or under half the reads); `pulse-cost` fails a burst whose pulses were not
read during it; every other check needs the answers or reads themselves. A firmware that sleeps
forever fails every behaviour check.

**A spinning firmware (D3).** The peer samples `ExecutedInstructions` every 100 ms. Over
2 000 000 it writes `CUT ... reason=busy:...`, halts the CPU (flown, qt01: the run goes on to `END`
with exit 0) and samples as before. `idle-cost` then fails with that reason line; the checks of what
was not done fail for their own reasons; nothing is void. A `k_yield` loop is cut at the first
sample, 0.1 virtual s: the whole 30 s run took 8.1 to 9.3 s of wall time and 738 to 793 MiB
(qt01-probe1, qt01-fix1); a polled flag (`while (!flag) {}`) is cut the same way (5.0 s, 694 MiB).

**What the cap does not see.** A branch to itself, `for (;;);`, is not counted by Renode: with
interrupts open the count runs at a sleeping firmware's rate (293 000/s ticking, 30 800/s tickless,
qt01-probe1, qt01-spin1), with interrupts locked, as after a fatal halt, it stands still. So the cap
and R6 see a `k_yield` loop, a polled flag and `k_busy_wait`, and not an empty loop. A firmware dead
at boot fails by the positive condition; a working one with `main` parked in such a loop passes
level 1 and fails R8 at level 2 (section 6).

**Completion and the processor budget.** `labkit.completion`'s trusted stamped line is
`<t_us> SAMPLE instr=` in `peer.log`, stamped by the peer's clock every 100 ms of virtual time; the
last one says how far the run came. The budget is set in step 4 at three times or more the
reference's most on the image (the smoke firmware: 7.0 to 9.7 s wall for 30 virtual s; 90 s stays
the estimate until then). On a node twice as slow as step 1's a spinner's whole run takes about
19 s, far under it, and the instruction count does not move with the node's load, so the verdict does
not either. The contract's never-sleeping row is the `yield_poller` mutant; one harness-only run of it
with the cap raised shows the fallback: at about 75 wall s a virtual second of spin (sk01-q5b) 90 s
is about 1.2 virtual s of 30, well under half, so it would still fail and not void.

**Void and FAIL.** An absent trusted event makes the run void; an absent firmware event is a FAIL.

| Check | Trusted events (absent: void) | Firmware events (absent: FAIL) |
|---|---|---|
| all | `MODEL`, `END`, every planned `REQ` and `EDGE`, every `WIN` (L2: `BWIN`), 300 `SAMPLE` | |
| `answers`, `answer-deadline` | `REQ` | `ANS` |
| `pulse-count` | `REQ`, `EDGE` | `ANS` |
| `temp-value` | `REQ` | `TEMPRD`, `ANS` |
| `temp-grid` | `END` | `START`, `TEMPRD` |
| `idle-cost` | `WIN`, `SAMPLE` (no CPU counter: void) | `ANS`, `TEMPRD`; `CUT` is a FAIL |
| `pulse-cost` | `BWIN`, `WIN` | `PRD` |
| `period-change` | `REQ` of the command | `START`, `TEMPRD`, `ANS` |
| `run-completes` | `END`, Renode exit 0, script marker | none |

**Gate items.** (a) 132 and 15 typed lines estimated, measured in step 3. (b) The first table above
goes into `docs/SCENARIO.md`. (c) EXPECTED from section 6, two levels, two seeds a row; the never-
sleeping row names `idle-cost`. (d) No `__arm__` in any patch; the pure functions are the same on
host and target. (e) labkit 1.2.0 or newer. (f) baseline per level: `build`, `run-completes`.
(g) Persona round after the gate. (h) `docs/margins.json` from reference runs on the image; R1,
R3, R4 are counted limits with their five solutions. (i) `labkit.sandbox`, `trusted-inputs` over
`main.c`, the access code, `include/`, `prj.conf`. (j) `labkit.completion`. (k) image from the
judged commit, no reference in it. (l) reference, starter and every row flown on the image.
(m) one machine; two equal reference rows compare `peer.log`; `evidence_files: ["peer.log"]`.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Share = fraction of seeds on which the named check fails. "Also" are the other checks that fail in
the same runs, on every seed unless a share is given. All shares below are of seeds 1..1000; seeds
50001..51000 caught every mutant on every seed too, with "also" shares within 0.04 of these.

**Level 1** (17 mutants, each the reference with one change)

| # | Mutant | The change | Named check | Caught | Also |
|---:|---|---|---|---:|---|
| 1 | `yield_poller` | `uart_poll_in` with `k_yield` (cut at 0.1 s) | `idle-cost` | 1.000 | `answer-deadline`, `answers`, `pulse-count`, `temp-grid`, `temp-value` |
| 2 | `msleep1_poller` | `uart_poll_in` with `k_msleep(1)`, a byte a round | `idle-cost` | 1.000 | `answer-deadline` |
| 3 | `uart_polled_by_timer` | the UART drained from a 10 ms `k_timer` | `answer-deadline` | 1.000 | |
| 4 | `flag_then_fixed_sleep` | flag looked at, else `k_msleep(100)` | `answer-deadline` | 1.000 | `temp-grid` |
| 5 | `flag_checked_every_1ms` | the same with `k_msleep(1)` | `idle-cost` | 1.000 | |
| 6 | `relative_sleep` | `k_sleep(period)` after the read | `temp-grid` | 1.000 | |
| 7 | `grid_from_boot` | multiples of the period since boot | `temp-grid` | 1.000 | |
| 8 | `period_hard_coded` | 1000 ms in the source | `temp-grid` | 1.000 | |
| 9 | `count_once_per_interrupt` | adds 1, not the value read | `pulse-count` | 1.000 | |
| 10 | `pulse_counted_twice` | adds 1 per work item, the empty second read too | `pulse-count` | 1.000 | |
| 11 | `pulses_read_on_request` | no pulse interrupt, the register read when asked | `pulse-count` | 1.000 | |
| 12 | `temp_read_every_wake` | reads the sensor at every wake | `temp-grid` | 1.000 | |
| 13 | `temp_read_on_request` | reads it while answering | `temp-grid` | 1.000 | |
| 14 | `stale_temperature` | answers with the value of one period ago | `temp-value` | 1.000 | |
| 15 | `nonce_ignored` | nonce 0 in the answer | `answers` | 1.000 | |
| 16 | `answer_before_complete` | answers at the sixth byte | `answers` | 1.000 | |
| 17 | `print_in_idle_loop` | `printk` and `k_msleep` in the idle loop | `idle-cost` | 1.000 | |

**Level 2** (30 rows: the 17 above on the level 2 reference, and 13 of its own)

| # | Mutant | The change | Named check | Caught | Also |
|---:|---|---|---|---:|---|
| 1 | `housekeeping_10ms` | a 10 ms `k_timer` left running | `idle-cost` | 1.000 | |
| 2 | `tickless_not_enabled` | no line in `app.conf` | `idle-cost` | 1.000 | |
| 3 | `check_every_10ms` | a thread waking every 10 ms to look | `idle-cost` | 1.000 | |
| 4 | `flag_then_sleep_to_next_read` | flag looked at, else sleep to the next grid instant (the longest timeout) | `answer-deadline` | 1.000 | `period-change`; `answers`, `pulse-count`, `temp-value` 0.758; `idle-cost` 0.077 |
| 5 | `period_change_ignored` | the command answered, the grid kept | `period-change` | 1.000 | |
| 6 | `new_grid_from_command` | new grid counted from the command's instant | `period-change` | 1.000 | `temp-grid` 0.189 |
| 7 | `old_timer_left_armed` | a second timer started, the first not stopped | `period-change` | 1.000 | `temp-grid` 0.189 |
| 8 | `new_period_on_old_origin` | `t0 + n * new_period` | `period-change` | 1.000 | `temp-grid` 0.477 |
| 9 | `change_loses_a_point` | new grid starts one new period after the old instant | `period-change` | 1.000 | |
| 10 | `work_grows_with_history` | every pulse recomputes over all stored pulses | `pulse-cost` | 1.000 | |
| 11 | `main_parks_in_empty_loop` | works from interrupts, `main` ends in `for (;;);` | `idle-cost` | 1.000 | |
| 12 | `busy_wait_to_the_grid` | `k_busy_wait` the last millisecond before a read | `idle-cost` | 1.000 | |
| 13 | `grid_timer_restarted_on_wake` | the period timer restarted at every wake | `temp-grid` | 1.000 | `period-change`; `idle-cost` 0.482 |

The level 1 rows at level 2 are all caught by the named check on every seed. Beyond their level 1
"also" they fail `period-change` (rows 1, 4, 6, 7, 12, 13 on every seed, row 8 on 0.844),
`pulse-cost` (rows 1, 11) and `idle-cost` (rows 3, and 4 on 0.251).

**Predicted as a whole row, not a required mutant at level 1:** `main_parks_in_empty_loop` passes
every level 1 check on every seed (idle 293 400 to 294 800/s, under R6); at level 2 it fails
`idle-cost` only (30 800/s and its work, over R8), row 11 above.

**Not separated on this twin: a print per pulse.** A 60 byte `printk` costs 2937 instructions
(qt01-probe1; 20 bytes 1057, 40 bytes 1997). On the reference it lands at 2671 to 2850 a pulse, a
work item a pulse with a 20 byte print at 2075 to 2207. A limit 25 % over the latter is at least
2943, and a rejected print would have to be 25 % over that: about 80 bytes. No limit does both for a
print a student writes, so `printk_per_pulse` is no longer a row and R9 passes it. The statement must
not claim that printing per pulse is caught.

**Gone: interrupts masked across a sleep.** `irq_lock` with `k_sleep` masks nothing (qt01-probe1).
`irq_lock` over `k_busy_wait` does mask (qt01-fix1), but on this twin the lock itself shows nothing
(pulses are counted in the register, the UART queues bytes); what shows is the busy wait. Held 1 ms
after each pulse, as a student debouncing the meter line might, it is stopped by R7 on 99.6 % of
seeds or more, which is the cap's subject and not masking, and no student writes it as a sleep. The
row is removed (level 1: 18 to 17).

**Nothing done.**

| Firmware | `answers` | `answer-deadline` | `pulse-count` | `temp-value` | `temp-grid` | `idle-cost` | `pulse-cost` | `period-change` | `run-completes` |
|---|---|---|---|---|---|---|---|---|---|
| sleeps forever (the starter) | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL (asleep, not working) | FAIL | FAIL | pass |
| dead at boot (fatal halt, interrupts locked: the count stands still) | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL (asleep, not working) | FAIL | FAIL | pass |

The last two columns are level 2's.

**Accepted alternatives** (must pass every check and host case; 1.000 on both bases at their level)

| Alternative | L | Differs from the reference in |
|---|---|---|
| `workqueue_and_msgq` | 1, 2 | answers from a work item (25 us), a pulse takes two work items and two reads |
| `one_thread_k_event_abs_sleep` | 1, 2 | one thread on `k_event` with the grid as its absolute timeout; reads 40 us late |
| `rearm_one_shot_to_next_point` | 1, 2 | a relative one-shot computed each time: every read one tick late, no drift |
| `answer_in_the_interrupt` | 1, 2 | answers from the UART interrupt in 5 us |
| `poll_thread_on_semaphores_k_poll` | 1, 2 | `k_poll` over semaphores, 40 us, pulses read 24 us after the edge |
| `tickless_at_level_1` | 1 | idle 4600/s instead of 308 000 |
| `heartbeat_100ms` | 1, 2 | a harmless 100 ms timer (idle 313 000/s at L1, 9400/s at L2) |
| `heartbeat_50ms` | 2 | a 50 ms timer (11 800/s) |
| `heartbeat_1s` | 2 | a harmless 1 s timer (5000/s) |

Host cases take any grid origin and any instant, state `grid_next` as "first instant later than
now" and fix the frame bytes only, so no case pins a choice of the reference.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/meter_io.c`, `include/meter.h`,
`prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/meter_pure.c`, `src/app.c`, `app.conf`.

```c
#define METER_REQ_LEN 7
#define METER_ANS_LEN 11
#define METER_REQ_SOF 0x7E
#define METER_ANS_SOF 0x7F
#define METER_CMD_READ 1
#define METER_CMD_PERIOD 2
#define METER_TICKS_PER_MS 2
struct meter_request { uint8_t cmd; uint16_t arg, nonce; };
struct meter_grid { int64_t origin; uint32_t period; };           /* ticks */

/* given (meter_io.c) */
uint32_t meter_period_ticks(void);
int64_t  meter_start(void);          /* waits for a tick edge, writes START, returns t0 = two ticks later */
int16_t  meter_temp_read(void);      /* 0.01 C */
uint32_t meter_pulses_take(void);    /* reads and clears the pulse register */
void     meter_send(const uint8_t *frame, size_t len);
void     meter_on_pulse(void (*cb)(void));        /* called in interrupt context */
void     meter_on_byte(void (*cb)(uint8_t byte)); /* called in interrupt context */

/* meter_pure.c, the student's */
uint8_t meter_crc8(const uint8_t *p, size_t n);
bool    meter_parse_request(const uint8_t f[METER_REQ_LEN], struct meter_request *rq);
void    meter_build_answer(uint8_t f[METER_ANS_LEN], const struct meter_request *rq,
                           uint32_t pulses, int16_t temp);
int64_t meter_grid_next(const struct meter_grid *g, int64_t now);  /* first instant later than now;
                                                                      the origin while now is before it */
void    meter_grid_change(struct meter_grid *g, int64_t now, uint32_t period_ticks);  /* L2 */

/* app.c, the student's */
void app_run(void);                  /* called by main, never returns */
```

Worked examples (printed by `meter.py`):

| Function | Examples |
|---|---|
| `meter_crc8` | `"123456789"` -> `F4`; `{00 01}` -> `07`; `{7E 01 00 00 34 12}` -> `DB` |
| `meter_parse_request` | `7E 01 00 00 34 12 DB` -> read, nonce `1234`; `7E 02 DC 05 EF BE F8` -> period 1500, nonce `BEEF`; `7E 01 00 00 34 12 DA` -> false |
| `meter_build_answer` | (read, `1234`, 0, 2150) -> `7F 01 34 12 00 00 00 00 66 08 14`; (read, `BEEF`, 187, -525) -> `7F 01 EF BE BB 00 00 00 F3 FD 41`; (period, `0001`, 70000, 0) -> `7F 02 01 00 70 11 01 00 00 00 D5` |
| `meter_grid_next` (origin 3, period 2000) | now 0 -> 3; 3 -> 2003; 6003 -> 8003 |
| `meter_grid_change` | (origin 3, period 2000) at 5000 to 3000 -> origin 6003; at 2002 to 1600 -> origin 2003; (10, 1600) at 10 to 4000 -> origin 1610 |

**`app.conf`.** The grader accepts blank lines, comments and `CONFIG_TICKLESS_KERNEL=y` or `=n`;
anything else fails `build`. The student owns it because turning the periodic tick off is the one
configuration decision a battery device stands on, and the level 1 reference shows its price
(306 000 instructions a second doing nothing). `CONFIG_SYS_CLOCK_TICKS_PER_SEC` is not on the list:
a 100 Hz tick would cost about 20 000 a second and blur R8, and the tick fixes R5's quantisation.
STM32F4 on this board has no Zephyr power states to enable.

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | 30 s, one run a level | D1 |
| Renode wall | 7.0 s tickless, 9.6 to 9.7 s ticking (level 1 draw, smoke firmware) | qt01-main1 |
| Whole evaluation | about 40 s: Zephyr build about 26 s (tm02), host suite 3 s, Renode 7 to 10 s, parsing under 1 s | estimate |
| Memory | about 760 MiB ticking (757 to 765), 720 tickless; pod peak 1.07 GB with builds | qt01-main1 |
| Spinner (cut at 0.1 s, halted) | `k_yield` 8.1 to 9.3 s wall, 738 to 793 MiB; flag 5.0 s, 694 MiB | qt01-probe1, qt01-fix1 |
| Log | 1077 lines, about 24 kB | qt01-main1 |
| Host study | 1000 seeds, two levels, all variants: about 180 s on two processes | `meter.py` |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `MeterPeer.cs` (registers, plan, windows, samples, cap), `meter_io.c`, `main.c`, a smoke firmware, the measurements of section 9 | every constant of section 9 has a number and a run id; the cap halts a spinner; R8 and R9 are set from them |
| 2 | plan generator from `meter.draw`, log parser and validator from `meter.evaluate`, host suite | 1000 seeds in range; the model's logs judged as here; a truncated log is void |
| 3 | reference for both levels | R1 to R12 on 40 seeds, margins at least 25 %, typed lines counted |
| 4 | image, starters, statement, hints, `scenario.yaml`, docs, processor budget | reference passes; starter passes its baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured** (constants of `meter.py`; medians, spread in the source comments). 100 instructions are 1 us.

| Constant | Value | Was | Run |
|---|---:|---:|---|
| asleep ticking with the grid timer / tickless with no timer, instr/s | 306 000 / 2326 | 307 000 / 4400 | qt01-main1 |
| boot to `START` | 10 647 instr, 106 us | 15 000, 500 us | qt01-cost2, fix1 |
| tickless expiry, nothing woken | 454 (373..502) | 300 | qt01-main1 |
| expiry, woken thread, sensor read: tickless / ticking | 1665 / 1283 | 1310 | qt01-cost2, fix1 |
| received byte | 135 | 250 | qt01-cost2 |
| answer less the byte interrupts: tickless / ticking | 2915 / 2666 | 3000 | qt01-cost2, fix1 |
| last request byte to first answer byte | 21 us | 7.66 us | qt01-cost2 |
| pulse interrupt / deferred pulse (two work items) | 79 / 1244 | 600 / 1400 | qt01-cost2 |
| `printk`, 20 / 40 / 60 bytes | 1057 / 1997 / 2937 | 6000 (60) | qt01-probe1 |
| one `k_msleep(1)` poll round | 1331, 1.5 ms apart | 1310 | qt01-probe1 |
| `main` in `for(;;);`: ticking / tickless, instr/s | 293 000 / 30 800 | counted as spinning | qt01-probe1, spin1 |
| grid instant to the read | 14 us (13..15) | 6 us | qt01-probe1 |
| tickless clock against virtual time | -2400 ppb | -5000 | qt01-probe1 |
| edge to status read; `k_yield` answer | 4.45 us; 9.51 us | | sk01-rest, sk01b-q5b |
| ticking clock fast | 10 000 to 10 215 ppb | | tc02; qt01 agrees |

**Flown by step 1** (was assumed): an absolute-timeout `k_timer` keeps the grid, ticking and
tickless; a pulse read in the handler gives one read an edge, a deferred one a second empty read;
`irq_lock` with `k_sleep` masks nothing and with `k_busy_wait` does; `uart_poll_in` once a
millisecond sees every byte with no overrun; the peer halts the CPU and the run reaches `END`; the
count does not move in WFI or in a halted CPU; a print costs instructions and no virtual time.

**Still assumed**

| What | In the model | Step | Measurement |
|---|---|---|---|
| the given start: tick edge to the `START` write | 3 us | 2 | with the new `meter_start()`, called late in a tick and early in one, `TEMPRD` against `START + 1000 us + n * period`, ticking and tickless: the offsets agree within a few us |
| level 2 draws, the period command, `BWIN` windows, `OVF` | as `meter.py` | 2 | a level 2 plan flown with the smoke firmware; a plan that overfills the register |
| work that grows with history | 40 instr per stored pulse and new pulse | 3 | the mutant as C; R9 catches it down to about 31 |
| the second, empty read of a deferred pulse | 3 us after the first | 3 | `PRD` times of mutant `pulse_counted_twice` |
| a real answer (parse, check value, build) | the smoke's 2915 / 2666 (it sends fixed bytes) | 3 | the reference's answer cost and latency |
| the alternatives' own costs (answer in the interrupt 2000 instr, their latencies and read lateness) | as `meter.py` | 3 | each alternative as C |
| a parked `main` with interrupt and work-queue traffic | the empty-loop rate plus the work | 3 | the row as C at both levels |
| absolute sleeps, `k_event`, `k_poll` as alternatives use them | behave as documented | 3 | the alternatives as C |

**A question for build step 2:** *can the peer read at each `SAMPLE` whether the CPU is waiting for
an interrupt, so that a firmware that never waits is seen without counting instructions?*
Measurement: log that state (if Renode exposes it) at every sample for a sleeping smoke firmware, for
`spin_for` and for a firmware under the level 1 draw. It serves if the sleeper reads "waiting" at
nearly all 300 samples and the empty loop at none.

**Second risk:** level 2 is small. A level 1 design on semaphores and a `k_timer` meets R8, R9,
R10 and R12 by adding the one line of `app.conf`; what is left is the period change (15 lines).
Measurement: in the persona round, how many level 1 solutions pass every level 2 check but
`period-change` with only that line, and the time they took. If most do in minutes, level 2 needs
a second subject (a wake source that must be armed and disarmed, for one).

**Not observable on the twin:** current and battery life; Sleep against Stop and the wake-up time
from Stop; byte time on the wire beyond the peer's 87 us spacing; flash wait states; stack depth; a
UART receiver that overruns while the core is asleep; **an empty infinite loop** (`for(;;);`), whose
instructions Renode does not count: 293 000/s ticking, the rate of a sleeping firmware, 30 800/s
tickless, and nothing at all with interrupts locked (qt01).

## Margins

Worst reference value over 1000 seeds a base (`meter.py`).

| Quantity | L | Limit | Seeds 1..1000 | 50001..51000 | Margin | Class |
|---|---:|---:|---:|---:|---:|---|
| answer latency, us | 1, 2 | 2000 | 21.0 | 21.0 | 99.0 % | fixed by construction |
| read after its grid instant, us | 1 | 2000 | 11.0 | 11.0 | 99.5 % | quantised (tick), clock drift |
| read after its grid instant, us | 2 | 2000 | 82.8 | 82.8 | 95.9 % | quantised, clock drift |
| read before its grid instant, us | 1 | 600 | 294.3 | 294.4 | 50.9 % | clock drift over 30 s |
| read before its grid instant, us | 2 | 600 | 0 | 0 | 100 % | tickless clock is slow |
| quiet windows together, instr/s | 1 | 600 000 | 307 780 | 307 767 | 48.7 % | varies with the draw |
| quiet windows together, instr/s | 2 | 18 000 | 4331 | 4363 | 75.8 % | varies with the draw |
| instructions a pulse in a burst | 2 | 5000 | 313 | 314 | 93.7 % | varies with the draw |
| instructions in 100 ms (cap) | 1 | 2 000 000 | 46 406 | 46 406 | 97.7 % | varies with the draw |
| instructions in 100 ms (cap) | 2 | 2 000 000 | 17 417 | 17 417 | 99.1 % | varies with the draw |

The costs behind these are measured except those listed in section 9. The measured reads of qt01
were -91 to -381 us ticking and -93 to -24 us tickless against a `START` written 106 us into a tick;
with the wait for the edge that 106 us is gone, which gives about +15 to -275 ticking and reads a
little late tickless, and the model's 294 us early, 83 us late.

## Decisions bent

1. **D2 and D5, "the idle cost of quiet windows".** The rate is taken over all quiet windows
   together, not window by window: per window, whether a temperature read fell into a short window
   moved a design next to the limit across it (a 20 ms timer at 15 010 instructions against a
   first limit of 15 000), a verdict of the draw.
2. **D5 and D6, the limits' arithmetic.** R2 is 2000 us, far more than the spike's 7.66 us plus
   25 %: it is placed between the designs that would pass and fail, not at the reference. R9 could
   not be taken "from the spike's Q3 numbers": Q3 gives a latency (4.45 us) and the second read,
   not instructions per pulse; 4000 rests on assumed costs until step 1.
3. **D4, "at least one inside every stretch in which a naive design would be asleep".** It holds
   for the six quiet stretches. Not every interval between two temperature reads has a request;
   the design that sleeps to the next read is caught on every seed all the same.
4. **D9, the printing idle loop and the dead firmware.** The console is moved off the
   concentrator's link (UART4), so printing is judged by its instructions, not by broken frames.
   "Dead" is taken as a firmware that died (a fatal halt that spins), "sleeps forever" as the
   starter; both pass `run-completes`, as the contract has the starter do.

Changed after build step 1 (tl02; the study with the measured costs and the old limits lost one row,
`printk_per_pulse`, on every seed):

5. **R8, 11 000 to 18 000/s.** A 50 ms timer with the reads is 10 305 to 11 817: it sat on 11 000.
   At 18 000 it is 34 % under and a 20 ms timer (24 975 at least) 39 % over.
6. **R9, 4000 to 5000.** A work item a pulse with a 60 byte print is 3899, 2.5 % under 4000. It cannot
   be 25 % under (limit 5199) while work that grows with history, 6479 at least, stays 25 % over
   (limit 5183): accepted at 22 % under, the history row 30 % over.
7. **The print-per-pulse row leaves** (section 6): 60 bytes cost 2937, not 6000.
8. **The given `meter_start()` waits for a tick edge** (build step 2 changes `meter_io.c`): the START
   write fell 106 us into a tick, and a call late in a tick would add up to 499 us to 290 us of drift
   against R5's 600.
9. **Empty loops** are not counted: the "dead at boot" row fails by the positive condition, not by
   `CUT`, and `main_parks_in_empty_loop` is a new level 2 row that passes level 1.
10. **The masked-sleep mutant is removed** (section 6).
