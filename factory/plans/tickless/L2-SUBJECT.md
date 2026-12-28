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
