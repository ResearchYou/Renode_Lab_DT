# QuietTick level 2: the second subject (prediction and design)

This file is the design record for the second subject of QuietTick level 2 (task qt05).
The first half (sessions, D3 table for S1 to S3, choice, prediction) was committed before
any model code; the second half adds the chosen subject's checks, draw, tables, statement,
hints, build steps and open points.

## 1. The six level 2 sessions (qt04-l2, image qt04-l2)

All six passed on the first judged run, no hints. Typed lines are `lines_changed` in each
`summary.json`; minutes are `minutes_at_pass`; "changed" is from each `journal.md`.

| Persona | Typed lines | Minutes | What changed | Difficulty feedback (rating, quote) |
|---|---:|---:|---|---|
| Ana Georgescu | 11 | 2.75 | `meter_grid_change`, tickless in `app.conf`, `answer()` handles cmd 2 after sending | 3/5; "finishes in one sitting"; asks for ABS_TICKS note |
| Andrei Ionescu | 26 | 7.43 | same, frame arrival tick queued with frame, re-arms timer | 2/5; "just set the tickless flag and fix the grid thing"; app.conf rule odd |
| Cristian Neagu | 11 | 4.40 | `meter_grid_change`, tickless, cmd 2 converts ms to ticks and retimes | 2/5; "one edit in the pure function, flip tickless on, handle cmd 2, done in one run" |
| Darius Stan | 12 | 12.00 | one-line `meter_grid_change`, tickless, cmd 2 after answering | 2/5; "changing like ten lines"; barely knows C |
| Ioana Popescu | 10 | 8.00 | same three edits; read all of problem.md first | 3/5; "the whole level fits in a few lines of C" |
| Sofia Martins | 13 | 8.67 | same; made `grid` static, cmd 2 with `k_uptime_ticks()` | 2/5; terms "burst", "quiet windows", "tickless kernel" undefined |

The level 2 reference differs from its starter in 10 lines (7 `app.c`, 2 `meter_pure.c`,
1 `app.conf`; `pace.changed_lines` on `reference/firmware-l2` from `levels/2/firmware`,
measured in this task). The hub gate (g) says FAIL-EASY. The floor for a level is 60
typed lines (LEDGER, 28 Dec 10:47).

## 2. D3: the three candidates before any model code

Sketches are in `l2/sketches/{s1,s2,s3}/` (full participant files, never compiled).
Typed lines are `pace.changed_lines(levels/2/firmware, sketch)` with the hub `pace.py`
command: S1 28, S2 51, S3 78. Requirements' limits are derived from the model's measured
constants: `RX_BYTE_INSTR=135`, `ANSWER_TICKLESS_INSTR=2915`, `THREAD_WAKE_TICKLESS_INSTR=1665`
(qt01-cost2), `TIMER_RATE_INSTR_S` (qt01-main1), tickless drift `TICKLESS_PPB=-2400`
(qt01-probe1), grid window -600/+2000 us (R5).

| | S1: foreign traffic, arm/disarm RX | S2: second periodic job (log line) | S3: deferred answer window |
|---|---|---|---|
| Requirements, sentence each, limit and source | R14 `foreign-cost`: instructions over drawn foreign-only windows <= 11 000/s (byte interrupt 135 x 42 bytes + 2326 idle = 7996 for a filter, disarmed <= 3136; rejected work-per-byte 1244 x 42 = 52 248; limit between, 27 %/60 %); R15 `foreign-answer`: own request right after foreign traffic answered within R2 2000 us (same 4 ticks) | R14 `log-grid`: log written once per `t0 + m*P2`, -600/+2000 us, no extra, unchanged by cmd 2 (R5 arithmetic; P2 from `LOG_PERIOD_MS`); R15 `log-value`: bytes (magic, seq, pulses at log, last temp, CRC) exact (counted); R16 `shared-wake`: instructions in a coincidence window <= 2900 (one wake 1665 + log work 400 = 2065; two threads 3330+400 = 3730; 29 % both sides; qt01-cost2) | R14 `deferred-deadline`: first answer byte of cmd 3 in `[tr+t, tr+t+1600 us]` (1600 = 3 ticks + 72 us drift; reference worst lateness ~857 us = 46 % under; early "not before t" exact/counted); existing answers/pulse-count/temp-value/grid apply; two pending overlap |
| Peer must stamp/count new | `FWIN open/close instr=` around foreign-only windows and `BYTE` lines (peer already sends `byte` plan lines and logs `BYTE`; needs FWIN and the given `meter_rx_disable/enable` in `meter_io.c`); trusted | `LOG_PERIOD_MS` register R (trusted, 0x14); `LOG` write register/collector, peer logs `LOGM b=` time + bytes (trusted, firmware gives bytes only); `CWIN open/close instr=` coincidence window (trusted) | None: existing `REQ` stamps give `tr` and frame arg, `ANS` gives first answer byte, `SAMPLE`/`WIN` unchanged. Plan generator writes cmd 3 frames; no new register, no new line |
| Firmware must not read ahead | Line bytes and plan; cannot know a burst is foreign before its first byte; peer plan hidden | `LOG_PERIOD_MS` is readable arithmetic; sensor/log values drawn only on access; no future plan; pulses atomic; temperature only last read | Only the frame's `t`; pulses/temperature read at answer time (R3/R4); no deadline register; future requests and plan hidden |
| Typed lines (pace.py, includes 10 existing) | 28 (below 60; needs resync/timeout or more state) | 51 (below 60; 63 with an 8-byte tick field in the record) | **78** (app.c 47, meter_pure.c 30, app.conf 1) |
| Wrong firmwares (each the check it fails) | `rx_left_on` filter keeps RX on -> foreign-cost; `rx_no_rearm` -> answer-deadline; `rx_rearm_5ms` misses own frame -> answer-deadline; `rx_disable_on_sof` -> answers; `rx_no_timeout` partial noise holds parser -> answers/answer-deadline | `log_missing` -> log-grid; `log_relative` -> log-grid; `log_grid_from_boot` -> log-grid; `log_every_temp_wake` -> log-grid; `log_two_threads` -> shared-wake; `log_changes_with_cmd2` -> log-grid; `log_stale_pulses`/`log_constant_seq` -> log-value | `defer_answers_immediately` -> deferred-deadline; `defer_no_tick_pad` -> deferred-deadline; `defer_early_half` -> deferred-deadline; `defer_late_past_window` -> deferred-deadline; `defer_poll_1ms` -> idle-cost; `defer_blocks_other` -> answer-deadline; `defer_single_slot` -> deferred-deadline; `defer_ignores_cmd3` -> answers/deferred-deadline |
| Accepted alternatives (differ in behaviour) | (1) disarm at first foreign byte and rearm on a quiet timer (reference); (2) filter at first byte keeping RX on (borderline 27 % under limit); (3) disarm on frame end after counting 7 bytes | (1) one timer to earliest due (reference); (2) two k_timers, one shared k_poll thread; (3) k_event absolute timeout thread; (4) log built in timer callback | (1) reference absolute earliest timer, 2-tick pad; (2) one-tick pad (answers ~285 us after t instead of ~785); (3) workqueue answer 25 us later; (4) answer in timer callback; (5) k_event absolute timeout 40 us late |
| Mistake run sees, host suite cannot | `rx_left_on` (parser pure functions pass; foreign-cost fails) | `log_two_threads` (pure log/grid functions pass; shared-wake fails); `log_relative` (pure grid_next passes; log-grid fails) | `defer_poll_1ms` (pure queue/parse functions pass; idle-cost fails); `defer_blocks_other` (pure funcs pass; answer-deadline fails) |
| Cost vs R8 18 000/s | Quiet windows unchanged 4331/s (qt04-margins-l2), 76 % under; foreign traffic measured separately by `foreign-cost` 11 000; R8 stays 18 000 | Reference with P2 1200..2000 ms: 2326 + 1665/1.5 + 2065/1.2 ~ 4 900/s, 73 % under; R8 stays 18 000 | Reference with 2 deferred requests a run: 4331 + (2*1665 + 2*2915)/15 s ~ 4 940/s, 72.5 % under; R8 stays 18 000 |
| Not observable | UART overrun or true line-idle detection; whether hardware drops bytes while RX off; current/battery | True wake count vs instruction count; Zephyr's timer coalescing of two k_timers; bus cost of a log write | Sub-tick request arrival beyond the drawn phase; timer expiry spread beyond the model's 14 us; current/battery |

**Choice: S3, the deferred answer window.** It is the only candidate whose natural reference
reaches the 60-line floor (78 typed lines) without padding; it needs no new peer line or
register (only cmd 3 frames in the plan, which the peer already carries), and its one new
numeric limit is clean to derive with 25 % margins on both its reference and its neighbours:
not-before is exact, the late bound is 1600 us, the reference lands at 785..857 us, the
nearest accepted alternative (workqueue) at ~883 us, the nearest late rejected design
(`defer_late_past_window`) beyond 3.2 ms, and no-pad is 143..215 us early on every seed.

**Prediction for S3 (before model code).** All eight new wrong rows are predicted caught on
every seed by their own check: `defer_answers_immediately`, `defer_no_tick_pad`,
`defer_early_half`, `defer_late_past_window`, `defer_single_slot`, `defer_ignores_cmd3`
(deferred-deadline), `defer_poll_1ms` (idle-cost), `defer_blocks_other` (answer-deadline).
The reference's smallest margin is predicted on `deferred-deadline` late: 857 us of 1600 us =
46.4 %; on R8 idle ~4 940 of 18 000 = 72.5 %; on the grid R5 50.9 % early and ~72 % late.

## 3. Chosen subject S3: deferred answer window in the model

**Requirements added to level 2 (R1 to R13 unchanged).** R14 `deferred-deadline`: a request
with command 3 (`METER_CMD_DEFER`) carries `t` in milliseconds in its argument; its answer's
first byte lies in `[tr + t, tr + t + 1600 us]` where `tr` is the last request byte's time
(`tr + t` exact/counted, late bound 1600 us derived in `l2/LIMITS.md`). Every request,
deferred included, is answered exactly once with the right bytes (R1), its pulses and
temperature satisfy R3/R4, and the temperature grid, period change, burst costs, idle cost
(R8 18 000/s) and deadlines for immediate requests hold while answers are pending. Two
deferred requests may overlap; both are answered in their windows.

**Checks and weights (level 2 total 28).** Existing: `build` 1, `host-tests` 1,
`answers` 3, `answer-deadline` 2 (immediate and period commands only), `pulse-count` 3,
`temp-value` 2, `temp-grid` 3, `idle-cost` 4, `pulse-cost` 2, `period-change` 3,
`run-completes` 1; new `deferred-deadline` 3. `answer-deadline` excludes command 3 so the
deferred answer is not demanded within 2000 us of its request.

**Draw (level 2).** Existing level 2 draw unchanged, plus two command-3 requests in cycle
1's quiet stretch, last bytes at `r-250 ms` and `r-100 ms` rounded to phase 250 us after a
tick ((t mod 500) = 250), delays drawn 260..360 ms (separate generator
`tickless-defer-2-seed`, so no earlier draw moves). Guarantees, checked in `test_meter.py`
on seeds 1..200: both frames do not overlap any other frame; both are pending when the
quiet request arrives; the two pending windows overlap (`t2 < t1 + d1`); both answer
windows end before the burst; phase 250 guarantees a no-pad design is 200 us early on every
seed; no pulse or request byte lies in a kept quiet `WIN`. The before-r window of cycle 1
is dropped by the clean-window filter (the request bytes are inside it).

**Wrong rows (upper table, both bases 1..200 and 50001..50200, all 1.000 caught).**

| Row | Change from reference | Named check | Caught | Also |
|---|---|---|---:|---|
| `defer_answers_immediately` | command 3 answered at once like a read | `deferred-deadline` | 1.000 | |
| `defer_no_tick_pad` | due tick one tick earlier (no pad) | `deferred-deadline` | 1.000 | |
| `defer_early_half` | answers after half of `t` | `deferred-deadline` | 1.000 | |
| `defer_late_past_window` | answers `t + w + 2w` | `deferred-deadline` | 1.000 | |
| `defer_poll_1ms` | polls with `k_msleep(1)` while pending | `idle-cost` | 1.000 | `deferred-deadline` |
| `defer_blocks_other` | thread sleeps to due, ignores frames | `answer-deadline` | 1.000 | `deferred-deadline` |
| `defer_single_slot` | one pending slot, second overwrites first | `deferred-deadline` | 1.000 | `answers`, `pulse-count`, `temp-value` |
| `defer_ignores_cmd3` | command 3 not parsed (the starter's pure parser) | `deferred-deadline` | 1.000 | `answers`, `pulse-count`, `temp-value` |

**Accepted alternatives (all pass everything on both bases).** Existing eight alternatives
pass 1.000 (or model 5 + heartbeats): `workqueue_and_msgq` (defer max 807 us),
`one_thread_k_event_abs_sleep` (828 us), `rearm_one_shot_to_next_point` (809 us),
`answer_in_the_interrupt` (787 us), `poll_thread_on_semaphores_k_poll` (822 us),
`heartbeat_1s/100ms/50ms` (803 us, idle 5 777 / 10 178 / 12 608). New
`defer_one_tick_pad` (one-tick pad; answers ~303 us after t, 1.000 pass) differs in
behaviour from the reference's two-tick pad. The nearest accepted to the late limit is
`one_thread_k_event_abs_sleep` at 828.4 us.

**Near the new limit (both bases; worst over 200 seeds).**

| Design | Answer after t, us | Distance to 1600 us | Check |
|---|---:|---:|---|
| reference | 803.4 | 49.8 % under | pass |
| nearest accepted (`one_thread_k_event_abs_sleep`) | 828.4 | 48.2 % under | pass |
| accepted `defer_one_tick_pad` (early side counted) | 299.5 (least) | 0 early | pass |
| rejected `defer_no_tick_pad` (early side counted) | -200.6 (max early) | exact 0 violated by 200.6 us | fail |
| rejected `defer_late_past_window` | 4003.4 (2403.4 after t+w) | 150.2 % over | fail |
| R8 idle: reference 5154.0 (base1) / 4976.4 (50001) | | 71.4 % / 72.4 % under | pass |
| R8 nearest accepted `heartbeat_50ms` | 12608.2 / 12431 | 30.0 % / 30.9 % under | pass |
| R8 nearest rejected `timer_20ms` | 27278 | 51.5 % over | fail |

**Limits changed after a study:** none (`DEFER_WINDOW_US=1600` and R8=18 000 were
committed in `efdaeb54` before the study; early side exact counted).

## 4. D6: reading order

`build`, `host-tests`, `trusted-inputs`, `run-completes`, `idle-cost`, `period-change`,
`pulse-cost`, `answer-deadline`, `deferred-deadline`, `temp-grid`, `answers`, `pulse-count`,
`temp-value`. The first failing check is its own for every new row: `defer_poll_1ms` ->
`idle-cost`; `defer_blocks_other` -> `answer-deadline`; `defer_single_slot` and
`defer_ignores_cmd3` -> `deferred-deadline` (ahead of `answers`/`pulse-count`/`temp-value`);
the rest -> `deferred-deadline`. It cannot hold for ten older level 2 rows whose old
conflicts remain: `flag_then_sleep_to_next_read` (period-change before its answer-deadline),
`flag_then_fixed_sleep` and `uart_polled_by_timer` (idle-cost first), `grid_timer_restarted_on_wake`
(idle-cost/period-change), `relative_sleep`, `grid_from_boot`, `period_hard_coded` (seed 2),
`temp_read_every_wake`, `temp_read_on_request` (period-change before temp-grid),
`pulses_read_on_request` (pulse-cost first), `nonce_ignored` (deferred-deadline before
answers). The statement keeps the older order note and puts `deferred-deadline` after
`answer-deadline`, before `answers`.

## 5. Statement's new paragraphs (no reference code)

> **Deferred answers** (`deferred-deadline`). A request with command 3 asks for its report
> later: its argument is `t` in milliseconds. Its answer must not be sent before `t` has
> passed since the request's last byte, and its first byte must be sent within 1600 us after
> that instant: if the last byte arrived at time `tr`, the first answer byte lies from
> `tr + t` to `tr + t + 1600 us`. A firmware that answers at once is early; one that sleeps
> in a millisecond loop or answers at the next grid instant is late or expensive. Two
> command-3 requests may be pending at once and their windows may overlap; both are answered
> once, in order of their due instants, and while they wait the temperature grid, the period
> command, the pulses and the deadlines of ordinary requests go on. The tick is 500 us, so
> count the tick the command is parsed in and leave at least one tick of margin in addition
> to it; at level 2 the tickless clock runs slightly behind the bench (about 17 us by the
> deferred time), and your timer wake costs about 14 us plus the answer time.
>
> The pure functions for the pending queue are in `meter.h`:
> `int meter_defer_insert(struct meter_defer *q, int n, int cap, uint16_t nonce, int64_t due)`
> inserts (nonce, due) keeping the queue sorted by due and returns the new count (no change
> when `n >= cap`); `bool meter_defer_take(struct meter_defer *q, int *n, int64_t now,
> uint16_t *nonce)` removes and returns true for the earliest entry when its due is not
> later than `now`, else false. `METER_DEFER_MAX` is 4. Examples: insert into empty
> (cap 4) `(0x1111, 700)` -> `[(0x1111,700)]`; then `(0x2222, 600)` -> `[(0x2222,600),
> (0x1111,700)]`; take at `now=650` returns true, nonce `0x2222`, leaving one entry. The
> frame is `7E 03 t_lo t_hi nonce_lo nonce_hi CRC8` and its answer is the ordinary 11-byte
> answer with command 3, pulses and last temperature at the answer time. Read
> `deferred-deadline` after `answer-deadline` in the report; the bench adds no register and
> no new log line for this command.

## 6. Eight hint headings

1. Command 3 is not answered at once; what does the request carry?
2. `t` starts at the last byte; ticks are 500 us and the time is ticks.
3. One tick of pad is not enough: which tick is the parse in?
4. Keep pending answers in a small queue, sorted by due tick.
5. Arm the one-shot timer for the earliest of the grid instant and the earliest due.
6. When the timer wakes, answer only what is due, then re-arm for the next earliest.
7. Do not sleep in a loop and do not answer before the due instant.
8. In `peer.log`, find the `REQ` last byte and `ANS` time; `deferred-deadline` names both.

## 7. Build steps in the tree and what each proves

| Step | Tree change | What it proves |
|---|---|---|
| peer | `MeterPeer.cs` unchanged (already sends arbitrary `req` bytes and logs `REQ`/`ANS`): generate cmd 3 `req` lines in the plan | a cmd 3 frame is sent at the drawn phase, `ANS` stamps the first answer byte, no new register/line is needed |
| plan | `trusted/tools/gen_plan.py` emits the two cycle-1 deferred requests and drops the affected `WIN`; validator `judge.py` reads `deferred-deadline` and excludes cmd 3 from `answer-deadline` | draw guarantees measured on 1000 seeds a level; the validator's verdicts equal the copy's `evaluate` on model logs |
| reference | C reference: the `l2/sketches/s3` logic (defer queue pure functions, timer armed to earliest grid/due, two-tick pad, answer at due) in `reference/firmware-l2` | passes every check on 40 seeds, no answer before `t`, worst lateness <=1200 us, idle <=13 500/s, processor budget unchanged (30 s) and no spin |
| wrong rows | cmd 3 mutations in `trusted/mutations/l2/` for the eight rows and EXPECTED lines `host-tests` where the pure queue is wrong | each row fails its named check at seeds 1 and 2 and nothing unexpected; all rows caught in the model on both bases |
| starter | level 2 starter stays level 1's reference plus stubs for `meter_defer_insert`/`meter_defer_take`; host suite red | starter passes `build` and `trusted-inputs` only; if run, fails `answers`, `deferred-deadline`, `idle-cost`, `period-change`, `pulse-count`, `temp-value` |
| statements | `ide/problem/problem.md` and `levels/2/problem/problem.md` get section 5's paragraphs, the two pure functions and examples, and the hint headings in `docs/hints.md` | no reference code in the surface; statement terms defined (`t`, `w`, tick, pending queue) |
| images | new tags from the judged commit; `docs/margins.json` adds the deferred late row (counted early row with five solutions); run reference, starter, eight rows at two seeds and the never-sleeping row | reference passes, margins >=25 % except counted, starter fails the same set, rows caught, budget/never-sleeping behave as qt04; `trusted-inputs` and repeat pair unchanged |

## 8. What could not be settled

- The model charges deferred parsing at the immediate-answer latency (`answer_lat_us`) and
  the wake+answer after the due tick at `grid_late_us` 14 us + `answer_lat_us` 21 us; the
  deferred timer wake itself was not measured on the twin (no flight in this task). The
  measured 14 us is a grid read; a `k_timer` wake might differ by a few us.
- Delays are drawn 260..360 ms and placed in cycle 1 only, so drift at the deferred instant
  is ~17 us; with a later request the 30 s drift (72 us) is still under the 1600 us limit
  but the margin shrinks by 55 us.
- The early side "not before t" is exact, so its five solutions are model designs (reference
  plus four accepted alternatives/one-tick pad), not five independently flown C trees.
- The poll wrong row's model idle cost (29 566/s) is an estimate from `POLL_WAKE_INSTR`
  per 1.5 ms round; the twin's `k_msleep(1)` wake pattern on tickless may differ.
- The sketch's 78 typed lines are uncompiled C; the build step's stub additions to the
  starter and real C may move the count by a few lines (still above 60 and under 250).
- No C was built, no Renode flight ran: the real-twin behaviour, image size, and the
  processor-seconds change of the reference are open until the build steps fly.
