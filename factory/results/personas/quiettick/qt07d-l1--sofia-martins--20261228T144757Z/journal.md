# Journal of Sofia Martins

## Block 1 (~min 5)
Read problem.md and the start files. Notes/equations before coding:
- Tick = 1/2000 s = 500 us. Deadline 2000 us = 4 ticks. Grid window [-600 us, +2000 us] around t0 + n*period.
- Answer = 11 bytes: 7F, cmd, nonce(2, LE), pulses(4, LE), temp i16(2, LE), CRC-8 of first 10.
- Request = 7 bytes: 7E, cmd, arg u16 LE, nonce u16 LE, CRC-8 of first 6.
- CRC-8: polynomial 0x07, initial 0, not reflected. I have not seen CRC before, so I take the algorithm from the statement literally: shift/MSB and XOR 0x07 when the top bit leaves. I will check against 0xF4 for "123456789".
- Grid next: if now < origin return origin, else n = floor((now-origin)/period)+1, next = origin + n*period. Test at now=origin gives origin+period.
Words that are not defined in the statement: SOF (I guess start-of-frame from 7E/7F), nonce (I guess a tag echoed in the answer), PERRD/OVF/BWIN (only in log table), "I2C"? none. "level 2" mentioned but not explained. "interrupt context" not explained. "tickless kernel" in prj.conf not explained.
Plan this block: write CRC-8 and parse_request in meter_pure.c, test with check.
Result: check says 12 of 20 right. All CRC-8 and parse_request cases PASS, including damaged bytes and the worked 0xF4. build_answer and grid_next still return zeros as expected (not written yet).
Feeling: confidence 3/5, frustration 2/5. The CRC definition was clear enough once I wrote the bit loop; I was surprised it worked first try. I am not sure my cast `(uint16_t)f[3] << 8` is the cleanest way in C but the compiler accepted it.
Next: write meter_build_answer and meter_grid_next, then check again before touching app.c. Remaining lines this block used: 24.
BLOCK DONE

## Block 2 (~min 22)
Doing: write meter_build_answer by putting each field into bytes 0..9 little-endian (nonce 2 bytes, pulses 4 bytes, temperature cast to uint16_t then 2 bytes) and CRC over the first 10; write meter_grid_next with the floor formula.
Expect: all 20 host cases PASS.
Result: check says 20 of 20 cases right. Negative temperature -525 encoded as F3 FD passed, large pulses 70000 passed, grid at large time 100000000010 -> 100000001610 passed.
Feeling: confidence 4/5, frustration 1/5. The pure part is done. The cast of int16_t -525 to uint16_t and shifting worried me, but the expected bytes match.
Next: app.c. Before coding, list what can wake the firmware and what each asks:
1. Pulse interrupt (meter_on_pulse): take meter_pulses_take() soon (register only holds 15) and add to a total counter. Needs a 32-bit counter read later for answers.
2. Byte interrupt (meter_on_byte): collect 7 bytes. On the last byte parse; if valid, answer with nonce, cmd, pulses, last temperature. Must wake a sleeping thread so first answer byte is sent within 2000 us. Sending 11 bytes from interrupt context seems unclear to me; I do not know if meter_send is allowed in interrupt context.
3. Timer/grid wake: at t0 + n*period read meter_temp_read() once. Sleeping until an absolute/relative number of ticks. k_sleep exists in the starter, but I only know relative k_sleep(K_TICKS(1)) from meter_io.c.
Unknown Zephyr words I will need: semaphore, interrupt context safety, K_TIMEOUT / k_sem. I may take a hint next block about how a thread sleeps and is woken by an interrupt.
BLOCK DONE

## Block 3 (~min 42)
Took hint 1 (reads the log before the code). I ran the untouched starter once to see a real log (`logs/run-01.log`, `output/peer.log`).
Log observations:
- `1306409 REQ i=0 k=6 b=da` is the 7th/last byte of a request; these lines come from the bench, my `byte_cb` must be called for each.
- No `START` line because my app never calls `meter_start()`.
- `PRD n=` would be produced by my `meter_pulses_take()` call; `EDGE` is the bench raising the pulse line. Until I call take, the register fills: the log shows many `OVF` lines.
- `TEMPRD v=` would be my `meter_temp_read()` call.
- `ANS b=` would be my `meter_send()` call at the first answer byte.
The run has 24 requests, period_ms=1900, and 16 temperature grid reads expected. The idle baseline starter already sleeps (27k instructions per 100 ms = 270k/s < 600k).
Plan for app.c: collect bytes in a 7-byte buffer in the interrupt callback; push a valid parsed request into a small queue and give a semaphore; pulse callback takes the pulse register immediately and adds it to a volatile 32-bit counter; main thread sleeps on the semaphore with a timeout until the next grid tick, reads the temperature when due, and sends answers from the queue. I am unsure whether `k_sem_give` is allowed from an interrupt callback, and whether `meter_send` is safe there (I will only call meter_send from the thread).
Result: wrote globals, pulse_cb and byte_cb; app_run is still the stub (not built yet this block).
Feeling: confidence 2/5, frustration 2/5. The Zephyr semaphore API is my biggest uncertainty; the C bit of the callbacks was not too bad.
Next: write the app_run loop and test with check/run-twin.
BLOCK DONE

## Block 4 (~min 64)
Doing: write app_run. Initialise the semaphore, read period, register pulse and byte callbacks, call meter_start() for t0, set grid origin t0, next=t0. Loop: if now>=next read temperature and set next=meter_grid_next(&grid, now); drain request queue building and sending each answer with current total_pulses and last_temp; sleep in k_sem_take until next grid tick (or until a request callback gives the semaphore).
Expect: build passes, all requests answered, 16 TEMPRD lines on grid, no OVF, pulse count matches, idle under limit.
Result: run 2 PASSED all 10 checks, 21 of 21 points! Build and host tests pass; every request answered in time with right bytes, pulse count right, temperature value and grid right, idle cost under limit. The seed was different from the starter run and still passed.
Feeling: confidence 5/5, frustration 1/5, very relieved. I was not sure k_sem_give from the byte callback would be allowed, and K_TICKS(next-now) compiled and woke the thread on time. I am still not 100% sure why the log says `MODEL tickless 1` while prj.conf has CONFIG_TICKLESS_KERNEL=n; that wording was not explained.
Next: session passed; write feedback.
BLOCK DONE

