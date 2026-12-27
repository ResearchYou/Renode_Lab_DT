# Tickless: an event-driven firmware that sleeps (design spec)

Branch `dev/tickless-spec`; scenario branch when built `stm32f4/tickless` (name proposals in
`../NEW-SCENARIOS.md`); candidate C1 of `../CANDIDATES-S3.md`. Status: spec. One STM32F4 machine,
one trusted C# peer (`MeterPeer.cs`, built in step 1; the spike's `TicklessProbe.cs` is its seed).
Host model [`meter.py`](meter.py), tests [`test_meter.py`](test_meter.py), C sketch for the line
count [`sketch_meter.c`](sketch_meter.c). Numbers are from `python meter.py --runs 1000 --jobs 2`
(seeds 1..1000) and `--first 50001`; "spike" is `../../spikes/tickless-probe/README.md` (runs
`sk01*`). Nothing of this scenario has run in Renode.

The design is fixed by the task brief D1 to D10. What was bent is listed at the end.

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
| `START` | W | the firmware is ready; the grid origin is two ticks after this write |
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
| R2 | 1 | The first answer byte follows the request's last byte within 2000 us | 2000 us | 4 ticks. The spike answers in 7.66 us (sk01-rest); the limit is set by the designs next to it (below), far above the 25 % rule | 99.6 % (fixed by construction) |
| R3 | 1 | The pulse count of an answer is every pulse up to the request (one raised in the last 20 us may be left out) and at most every pulse up to the answer | exact | section 2; 20 us covers the spike's 4.45 us edge latency | counted |
| R4 | 1 | The temperature of an answer is the last one read (one read between request and answer may be used) | exact | | counted |
| R5 | 1 | The temperature is read exactly once for each grid instant `t0 + n * period`, from 600 us before to 2000 us after it, and at no other time | -600 / +2000 us | early: the ticking kernel clock runs 10 000 to 10 215 ppb fast (tc02), 300 us in 30 s; late: a relative sleep loses a tick (500 us) a period (sk01 Q4) and is out after four periods | 50.1 % early, 99.7 % late (L1) |
| R6 | 1 | Over the quiet windows together the CPU executes at most 600 000 instructions a second, while the firmware answers at least 90 % of the requests and makes at least half the reads | 600 000/s | a ticking idle kernel costs 307 000/s (3 074 729 in 10 s), a `k_msleep(1)` poller 877 000/s, both sk01 | 48.4 % (varies with the draw: the reads inside the windows) |
| R7 | 1 | The firmware never executes more than 2 000 000 instructions in 100 ms | 2 000 000 | a spinning firmware executes 10 000 000 (sk01-q5b) | 97.2 % (varies) |
| R8 | 2 | As R6 with 11 000 instructions a second | 11 000/s | asleep tickless 4400/s (44 116 in 10 s, sk01b-q14c), the ticking kernel 307 000/s | 45.4 % (varies) |
| R9 | 2 | A burst of pulses costs at most 4000 instructions a pulse beyond the firmware's own idle rate, and nine tenths of its pulses are read during it | 4000 | from the spike's 4.45 us (445 instructions) to the first status read and two reads an edge; the costs behind it are assumed (section 9) | 80.8 % (varies) |
| R10 | 2 | A request during a burst of pulses is answered within R2 | 2000 us | as R2 | as R2 |
| R11 | 2 | After the period command the next instant of the old grid is read, then every new period from it; no instant lost, doubled or added; the command is answered | as R5 | | 92.2 % (quantised) |
| R12 | 2 | A request at a drawn instant inside a quiet stretch of several seconds is answered within R2 | 2000 us | as R2 | as R2 |
| R13 | 1/2 | `app.conf` holds nothing but `CONFIG_TICKLESS_KERNEL=y` or `=n` | allow-list | section 7 | exact |

**Where the designs next to each limit land** (the study's "near a limit" rows; host model, costs as
in section 9, seeds 1..1000):

| Limit | Accepted, nearest | Rejected, nearest | A design on the line |
|---|---|---|---|
| R2, 2000 us | a flag looked at every 1 ms: 1.5 ms (25 % under; it fails R6) | every 2 ms: 2.5 ms (25 % over), fails R2 on 99.7 % of seeds and R6 on all | none |
| R5, +2000 us | a one-shot computed to the next point: 520 to 670 us | a relative sleep: past 2000 us from the fifth period on | none |
| R6, 600 000/s | a 10 ms housekeeping timer: 338 000 (44 % under) | a flag looked at every 2 ms: 773 000 (29 % over) | a `k_msleep(5)` poll, 521 000 (13 % under): it fails R2 by 2.75 times, so the run's verdict does not hang on R6 |
| R8, 11 000/s | a 100 ms timer: 7500 to 9000 (18 % under) | a 20 ms timer: 13 500 to 20 600 (23 % over) | a 50 ms timer: 9000 to 11 900, decided by the unmeasured cost of an expiry; step 1 measures it and moves the limit (section 9) |
| R9, 4000 | a work item a pulse and a 20 byte `printk`: 3210 (20 % under) | a 60 byte `printk` a pulse: about 7000 | a print of 30 to 40 bytes a pulse; step 1 measures the cost of a byte |
| R7, 2 000 000 | a `k_msleep(1)` poller: about 120 000 | a spinner: 10 000 000 | a busy wait of 20 ms at boot; the statement says not to busy-wait |

**Lost wake-ups (D6).** `k_sem_take`, `k_msgq_get`, `k_poll` on a semaphore, queue or signal and
`k_event_wait` with `reset=false` remember what was posted before the wait, so a design built on
them cannot lose a wake-up. A flag followed by `k_sleep` can: the request waits for the sleep to
end. `k_wakeup` before the sleep has begun is lost, and `k_event_wait` with `reset=true` wipes
events posted before the call. The flag design is graded (R12); the last two are only as visible
as their narrow windows and are left to the statement.

**Level 1 and the tick.** At level 1 both settings pass. The level 2 starter is the level 1
reference; its idle rate is 310 000/s, so R8 cannot be met without turning tickless on.

## 4. Stimulus

`TL_SEED` draws; the firmware never sees it. One run of 30 virtual s; each level has its own draw.

| Draw | Range |
|---|---|
| period | 800..2000 ms in steps of 100, never 1000 (what a source hard-codes) |
| L2 new period | the same set, at least 300 ms away, never a divisor of the old one (else a grid kept on the old origin looks right) |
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
2 000 000 it writes `CUT ... reason=busy:...`, halts the CPU (assumed, step 1) and lets the run go
on to `END`, sampling as before. `idle-cost` then fails with that reason line; the checks of what
was not done fail for their own reasons; nothing is void. A `k_yield` loop is cut at the first
sample, 0.1 virtual s: about 8 s of wall time for the spin (75 wall s a virtual second, sk01-q5b)
and about 810 MiB (extrapolated from the spike's RSS of 1317 MiB after 1.2 s and 1891 after 2.2 s).
With the CPU halted the rest of the run is cheaper than a sleeping one, so the worst evaluation
costs about 30 s of Renode.

**Completion and the processor budget.** `labkit.completion`'s trusted stamped line is
`<t_us> SAMPLE instr=` in `peer.log`, stamped by the peer's clock every 100 ms of virtual time; the
last one says how far the run came. The budget is set in step 4 at three times or more the
reference's most on the image, 90 s by today's estimate (at most 30 processor seconds for 30
virtual s: 18 s wall asleep, sk01-rest; 26 s wall and CPU for TideMark's 30 s, tm02). The cap comes
first: on a node twice as slow as the spike's the spinner has spent 2 x (10 s of start-up + 8 s of
spin) = 36 s when it is cut, under 90 s, and the reference 60 s. The instruction count itself does
not move with the node's load, so the verdict does not either. The contract's never-sleeping row is
the `yield_poller` mutant; one harness-only run of it with the cap raised shows the fallback: 90 s
of budget is about 1.2 virtual s of 30, well under half, so it would still fail and not void.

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

## 6. Mutants and accepted alternatives (predictions before any Renode run)

Share = fraction of seeds on which the named check fails. "Also" are the other checks that fail in
the same runs, on every seed unless a share is given. All shares below are of seeds 1..1000; seeds
50001..51000 caught every mutant on every seed too, with "also" shares within 0.04 of these.

**Level 1** (18 mutants, each the reference with one change)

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
| 16 | `answer_before_complete` | answers at the sixth byte | `answers` | 1.000 | `temp-value` 0.002 |
| 17 | `print_in_idle_loop` | `printk` and `k_msleep` in the idle loop | `idle-cost` | 1.000 | |
| 18 | `interrupts_masked_in_sleep` | interrupts served only when a 100 ms sleep ends | `answer-deadline` | 1.000 | `pulse-count`, `temp-grid` |

**Level 2** (31 rows: the 18 above on the level 2 reference, and 13 of its own)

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
| 11 | `printk_per_pulse` | a 60 byte print per pulse | `pulse-cost` | 1.000 | |
| 12 | `busy_wait_to_the_grid` | `k_busy_wait` the last millisecond before a read | `idle-cost` | 1.000 | `pulse-cost` 0.066 |
| 13 | `grid_timer_restarted_on_wake` | the period timer restarted at every wake | `temp-grid` | 1.000 | `period-change`; `idle-cost` 0.482 |

The level 1 rows at level 2 are all caught by the named check on every seed. Beyond their level 1
"also" they fail `period-change` (rows 1, 4, 6, 7, 12, 13, 18 on every seed, row 8 on 0.845),
`pulse-cost` (rows 1, 11, 18) and `idle-cost` (rows 3, 4).

**Nothing done.**

| Firmware | `answers` | `answer-deadline` | `pulse-count` | `temp-value` | `temp-grid` | `idle-cost` | `pulse-cost` | `period-change` | `run-completes` |
|---|---|---|---|---|---|---|---|---|---|
| sleeps forever (the starter) | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL (asleep, not working) | FAIL | FAIL | pass |
| dead at boot (fatal halt, spins) | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL (`CUT`) | FAIL | FAIL | pass |

The last two columns are level 2's.

**Accepted alternatives** (must pass every check and host case; 1.000 on both bases at their level)

| Alternative | L | Differs from the reference in |
|---|---|---|
| `workqueue_and_msgq` | 1, 2 | answers from a work item (25 us), a pulse takes two work items and two reads |
| `one_thread_k_event_abs_sleep` | 1, 2 | one thread on `k_event` with the grid as its absolute timeout; reads 40 us late |
| `rearm_one_shot_to_next_point` | 1, 2 | a relative one-shot computed each time: every read one tick late, no drift |
| `answer_in_the_interrupt` | 1, 2 | answers from the UART interrupt in 5 us |
| `poll_thread_on_semaphores_k_poll` | 1, 2 | `k_poll` over semaphores, 40 us, pulses read 24 us after the edge |
| `tickless_at_level_1` | 1 | idle 6000/s instead of 310 000 |
| `heartbeat_100ms` | 1, 2 | a harmless 100 ms timer (idle 313 000/s at L1, 9000/s at L2) |
| `heartbeat_1s` | 2 | a harmless 1 s timer |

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
int64_t  meter_start(void);          /* writes START, returns t0 = the tick two ticks later */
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
(310 000 instructions a second doing nothing). `CONFIG_SYS_CLOCK_TICKS_PER_SEC` is not on the list:
a 100 Hz tick would cost about 20 000 a second and blur R8, and the tick fixes R5's quantisation.
STM32F4 on this board has no Zephyr power states to enable.

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | 30 s, one run a level | D1 |
| Renode wall | about 18 s tickless, about 25 s ticking | spike Q6: 17.4 and 18.3 s asleep with ten requests; ticking scaled from q14 (10.9 against 9.1 s for 10 virtual s) |
| Whole evaluation | 50 to 60 s: Zephyr build about 26 s (tm02), host suite 3 s, Renode 18 to 25 s, parsing under 1 s | estimate |
| Memory | about 750 to 900 MiB Renode; pod under 1 GiB | sk01-rest (739 MiB), a ticking run assumed alike |
| Log | about 1000 lines | `meter.py` |
| Host study | 1000 seeds, two levels, all variants: 162 s on two processes | `meter.py` |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `MeterPeer.cs` (registers, plan, windows, samples, cap), `meter_io.c`, `main.c`, a smoke firmware, the measurements of section 9 | every constant of section 9 has a number and a run id; the cap halts a spinner; R8 and R9 are set from them |
| 2 | plan generator from `meter.draw`, log parser and validator from `meter.evaluate`, host suite | 1000 seeds in range; the model's logs judged as here; a truncated log is void |
| 3 | reference for both levels | R1 to R12 on 40 seeds, margins at least 25 %, typed lines counted |
| 4 | image, starters, statement, hints, `scenario.yaml`, docs, processor budget | reference passes; starter passes its baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured by the spike** (constants of `meter.py`):

| Constant | Value | Run |
|---|---|---|
| instructions a microsecond | 100 | sk01b-q5b |
| one idle tick | 154 instructions (307 000/s) | sk01b-q14c |
| asleep tickless | 4400/s (boot inside) | sk01b-q14c |
| a `k_msleep(1)` round | 1310 instructions, 1.5 ms apart | sk01b-q5b |
| request to first answer byte | 7.66 us (9.51 for the `k_yield` loop) | sk01-rest, sk01b-q5b |
| edge to status read | 4.45 us, and a second read of 0 | sk01-rest |
| relative 1000 ms sleep | 1 000 490 us ticking, 1 000 505 tickless | sk01b-q14c |
| ticking clock fast | 10 000 to 10 215 ppb | tc02 (TimeCage) |

**Assumed, step 1 measures** (value in the model): boot 15 000 instructions; a tickless `k_timer`
expiry that wakes nothing, 300; a woken thread that reads the sensor, 1310; a received byte, 250;
an answer, 3000; a pulse interrupt, 600; a work item of a deferred pulse, 700; a 60 byte `printk`,
6000; `START` written at 0.5 ms.

**Kernel and emulator behaviour the model relies on, assumed, step 1 flies it as C** (no
`CONFIG_ASSERT`, so nothing is taken from an assertion):
- a `k_timer` started with an absolute timeout keeps the grid, ticking and tickless;
- a read of the pulse register in the interrupt handler lowers the line before the return, so there
  is no second read; a deferred read gives the spike's empty second read (mutant 10);
- interrupts masked across a sleep delay the handlers until the sleep ends (mutant 18). Zephyr's
  `irq_lock` belongs to the thread, so `k_sleep` with a lock held may not mask at all; if step 1
  finds no C form that does this, the row is replaced by a lock held over a busy wait, or removed;
- `uart_poll_in` in a loop with `k_msleep` sees every byte of a frame sent 87 us apart (the model
  has it read one a round), with no overrun (mutant 2);
- the peer can halt the CPU at a sample and the run still reaches `END` (D3);
- `ExecutedInstructions` does not grow while the CPU is in WFI (spike: consistent, not shown);
- a print to UART4 costs instructions and no virtual time.

**The spec's first risk, as a question for the first build brief:** *does a tickless `k_timer`
expiry cost what R8 assumes, so that a 10 or 20 ms housekeeping timer lands clearly over 11 000
instructions a second and a 100 ms timer clearly under?* Measurement: the smoke firmware, tickless,
30 s, with no timer and with a `k_timer` of 10, 20, 50, 100 and 1000 ms; instructions a second from
the `SAMPLE` lines. The limit is then put between the 20 ms and the 100 ms figures, 25 % from each
if they allow it, and 50 ms is named as inside or outside.

**Second risk:** level 2 is small. A level 1 design on semaphores and a `k_timer` meets R8, R9,
R10 and R12 by adding the one line of `app.conf`; what is left is the period change (15 lines).
Measurement: in the persona round, how many level 1 solutions pass every level 2 check but
`period-change` with only that line, and the time they took. If most do in minutes, level 2 needs
a second subject (a wake source that must be armed and disarmed, for one).

**Not observable on the twin:** current and battery life; Sleep against Stop and the wake-up time
from Stop; byte time on the wire beyond the peer's 87 us spacing; flash wait states; stack depth; a
UART receiver that overruns while the core is asleep.

## Margins

Worst reference value over 1000 seeds a base (`meter.py`).

| Quantity | L | Limit | Seeds 1..1000 | 50001..51000 | Margin | Class |
|---|---:|---:|---:|---:|---:|---|
| answer latency, us | 1, 2 | 2000 | 7.7 | 7.7 | 99.6 % | fixed by construction |
| read after its grid instant, us | 1 | 2000 | 6.0 | 6.0 | 99.7 % | quantised (tick), clock drift |
| read after its grid instant, us | 2 | 2000 | 155.5 | 155.5 | 92.2 % | quantised, clock drift |
| read before its grid instant, us | 1 | 600 | 299.3 | 299.4 | 50.1 % | fixed by construction (clock drift over 30 s) |
| read before its grid instant, us | 2 | 600 | 0 | 0 | 100 % | tickless clock is slow |
| quiet windows together, instr/s | 1 | 600 000 | 309 817 | 309 804 | 48.4 % | varies with the draw |
| quiet windows together, instr/s | 2 | 11 000 | 5978 | 6002 | 45.4 % | varies with the draw |
| instructions a pulse in a burst | 2 | 4000 | 764 | 765 | 80.8 % | varies with the draw |
| instructions in 100 ms (cap) | 1 | 2 000 000 | 56 550 | 56 060 | 97.2 % | varies with the draw |
| instructions in 100 ms (cap) | 2 | 2 000 000 | 26 790 | 26 900 | 98.7 % | varies with the draw |

Every margin rests on the assumed constants of section 9. The smallest is level 2's idle rate, the
one limit whose value step 1 is expected to move.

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
