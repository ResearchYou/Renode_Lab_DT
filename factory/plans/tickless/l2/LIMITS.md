# Limits of the level 2 second subject (derived before the study)

Committed before any study seed ran; none is changed after a study.

| Requirement | Limit | Derivation (one sentence of arithmetic) |
|---|---:|---|
| R14 `deferred-deadline`, late side | 1600 us | The request's last byte at phase 250 us leaves the processing tick 271 us in (phase 250 + answer latency 21 us); the reference pads two ticks (1000 us), the tickless clock is slow by at most 17 us at cycle 1 (2400 ppb x 7.5 s), wake 14 us + answer 21 us, so the worst reference answer is 1000 - 271 + 17 + 14 + 21 = 781..~860 us; 1600 us leaves 46 to 51 % from that and 45 % from the nearest accepted (workqueue ~825 us), while `defer_late_past_window` answers 4000 us (150 % over) and a 5 ms poll is far over. |
| R14 `deferred-deadline`, early side | exact (0 us, counted) | "not before t" has no positive tolerance; five correct designs answer at or after t with one or more ticks of pad: reference, workqueue_and_msgq, one_thread_k_event_abs_sleep, answer_in_the_interrupt, defer_one_tick_pad. |
| R8 `idle-cost` (unchanged) | 18 000 instr/s | Old level 2 reference worst 4602/s (qt04-margins-l2); two deferred answers a run add at most 2 x (1665 wake + 2915 answer) = 9160 instructions over at least 14 s of quiet windows = 654/s, so <= 5256/s, 70.8 % under 18 000; the nearest accepted 50 ms heartbeat is 11 452/s (36 % under) and the nearest rejected 20 ms timer 24 450/s. |
| R2 `answer-deadline` (unchanged, immediate requests only) | 2000 us | As R2; `defer_blocks_other` holds the quiet request of cycle 1 behind the first deferred sleep for at least 10 ms (delay 260..360 ms after arrival at r-250 ms), over 2000 us by at least 8 ms. |
