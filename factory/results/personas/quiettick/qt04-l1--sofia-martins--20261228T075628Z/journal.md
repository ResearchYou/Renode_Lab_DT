# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md carefully. Things I do not understand yet and will look up or ask:
- CRC-8: polynomial 0x07, initial 0, "not reflected" (I know CRC only by name; the bit rule is: shift left, XOR 0x07 when MSB was 1).
- SOF (start of frame? 0x7E/0x7F), nonce (the 2-byte tag to copy into the answer), PERRD (period read?), WIN/BWIN (quiet/burst window), OVF (overflow), EDGE/PRD.
- "u16", "u32", "i16" mean unsigned/signed integers of those bit widths. Little-endian: low byte first (confirmed by the worked example 0x1234 -> 34 12).
- "not reflected" is not explained anywhere in the workspace; I will interpret it as the standard MSB-first shift and check against 0xF4 for "123456789".

Grid equation: next(g, now) = origin if now < origin, else origin + (floor((now-origin)/period) + 1)*period. So strictly later than now.

What can wake the firmware (before any code):
1. Pulse interrupt (meter_on_pulse): must call meter_pulses_take() soon and add the returned count to a running total.
2. Byte interrupt (meter_on_byte): collect 7 bytes; on complete valid request, build answer using current pulse count and last temperature and send it within 2000 us.
3. Timer / grid instant t0 + n*period: read temperature exactly once within [-600, +2000] us of each instant, nowhere else.
4. Nothing to do: must block/sleep (not busy loop) to stay under 600000 instructions/s.

Plan: make meter_pure.c pass the host tests first, then design app.c around those three wake sources. Starting with the pure functions now (CRC + parse + build + grid_next). Expect host tests to pass on first try if the CRC rule is right.

## Block 1, check 1 (~min 23)
Doing: wrote meter_crc8 (MSB-first shift with 0x07), meter_parse_request, meter_build_answer, meter_grid_next, and also meter_grid_change (trivial with grid_next, even though level 2).
Result: 20 of 20 host cases right. CRC rule confirmed by 0xF4, 0x07, 0xDB. The negative temperature case (-525 -> F3 FD) went through my (uint16_t) cast correctly.
Feeling: confidence 4/5, satisfaction 4/5. The pure maths part I understand; the "not reflected" wording is still technically undefined in the statement, I just guessed the usual convention and the examples confirmed it.
Next block: write app.c. Design idea: one main loop sleeping until the next grid instant with k_sleep / k_timer, pulse ISR adds meter_pulses_take() to a volatile total, byte ISR assembles 7 bytes and on a valid frame posts to a thread or sends directly? Sending in interrupt may be unsafe; need to check meter_io.h/main behavior. Also need to be woken by bytes within 2000 us = 4 ticks, so byte ISR should wake a thread via k_sem_give (that is interrupt-safe). The main thread waits for either grid time or request work (k_sem_take with timeout). Temperature value: last temperature read, one read between request and answer allowed — simplest: answer with last grid temperature. Pulse count: current total in answer. Also need to check that sleep timeout based on k_uptime_ticks aligns with grid instants and that reading temperature within window is achieved by waking a bit early? Tick is 500 us, window starts 600 us before; waking at tick boundary near t0+n*period should be within [-500,+500] us. Need to ensure tickless kernel? prj has CONFIG_TICKLESS_KERNEL=n and app.conf empty at level 1, so a ticking kernel costs ~306k instructions/s which passes idle-cost. Good: normal k_sleep is fine. But wake granularity tick 500 us, I should align to tick before or at instant. meter_start returns t0 two ticks later, so t0 is a tick edge. If I call k_sleep(K_TIMEOUT_ABS_TICKS(next))? Need Zephyr API uncertainty.
## Block 2, before editing app.c (~min 25)
Read meter_io.c and main.c. Notes:
- meter_start() sleeps one tick, writes START, returns k_uptime_ticks()+2, so t0 is a tick edge and period ticks = ms*2 is also whole ticks. Every grid instant is a tick edge. Reading exactly at the wake tick should be within [-600,+2000] us.
- Pulse ISR masks the line and meter_pulses_take() unmasks it. I will call meter_pulses_take() inside the pulse callback and add to a volatile uint32_t total. Register holds at most 15, so taking immediately in the ISR is safest.
- Byte callback runs in interrupt context. I will assemble 7 bytes in the ISR, validate with meter_parse_request, push the request into a small ring queue and k_sem_give(). Main sends the answer. Queue handles close requests without overwriting.
- Main loop: register callbacks, meter_start(), grid origin t0, period meter_period_ticks(). Sleep on k_sem_take with timeout until next grid instant. On timeout read temp once and advance. On request, dequeue all, build answer with current pulse total and last temp, meter_send.
- app.conf stays empty, tickless off -> ~306k instructions/s when sleeping passes idle-cost.
Expect first run maybe deadline or temp-grid issues; will read report.

## Block 2, run 1 (~min 67)
Doing: wrote app.c with pulse ISR taking pulses, byte ISR assembling/validating 7-byte frames into an 8-entry ring and giving a semaphore, main loop sleeping on k_sem_take until the next grid tick or a request. Had to shorten by removing braces because I hit the 60-line allowance.
Result: seed 1206373901: all 10 checks PASS, 21/21 points, 44/44 pure cases. Answers, deadline, pulse count, temp value, temp grid and idle cost all green on the first run.
Feeling: confidence 5/5, relief 5/5, satisfaction 5/5. The tick-edge alignment observation from meter_io.c paid off; I was worried about the 2000 us deadline and about close requests, but the ring queue and semaphore worked.
Next: none for level 1; wait for the harness's feedback request.

BLOCK DONE