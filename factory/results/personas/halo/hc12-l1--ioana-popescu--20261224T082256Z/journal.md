# Journal of Ioana Popescu

## Block 1, start (~min 0)
Just sat down. Read problem.md from top to bottom (level 1). Okay, HALO-7 flight computer, SYNC/HK within 2 ms, three concurrency faults somewhere in the starter. I know C and structs, but Zephyr threads and mutexes are new to me (I know volatile/uint8_t only vaguely). First I'll run the untouched starter to see what fails, like the instructions say.

Expect: builds, fails hk-deadline and hk-latency around CAL windows and science pass.

## Block 1, run 1 (~min 10)
Result: exactly as predicted: build/boot and 9 checks pass, hk-deadline and hk-latency fail (p99 13.1 ms, max 24.7 ms). Late frames start at 302 (CAL at 3.0 s) and then EVERY frame stays ~10.6 ms late until the end.
Diagnosis from report + b1-cal.txt + code:
- At CAL, meteo holds info_lock (a k_sem, so no priority inheritance) for the 13 ms calibration (and params_persist CRC-32 of 4 KiB), and telemetry prio 8 preempts meteo prio 10 -> bus_sched waits 22-24 ms.
- After that stall, HK is always one SYNC behind: sync_tick is a k_sem with max count 1, so a second SYNC during the stall loses its give; bus_sched takes only one frame per wake and stays permanently one frame late. I saw frames 302 and 303 come out 96 us apart, then frame 304 at 10.6 ms again. (source: report latency series and b1-cal.txt)
- Changing to a real mutex for info_lock gives priority inheritance, moving CAL/persist outside info_lock shrinks the critical section, and draining all queued SYNC frames per wake kills the one-frame lag.
Feeling: confidence 3/5, a bit anxious about touching kernel locks but the evidence is clear.
Next: apply these three fixes and run.

## Block 1, run 2 (~min 22)
Doing: info_lock is now a k_mutex (priority inheritance), meteo does CAL/params_persist before taking info_lock and only publishes the finished snapshot+chk under it, bus_sched drains all pending SYNCs per wake.
Expect: hk-deadline and hk-latency pass, all 11 green; meteo_chk should stay valid because the snapshot is published whole under the lock.
Result: huge improvement! p99 0.9 ms, but max 2.0 ms on a single frame, 941, at 9.5 s. From bc_evidence.log the TRACE cmd at 9500022 made the ISR spend ~2 ms building/sending the 513-byte reply (trace at 9501398, ack at 9501971), which delayed HK 941 to 2.016 ms. The unused trace_tick semaphore is a hint: send TRACE from a thread (prio 3, below bus_sched) instead of inside the halolink ISR.
Feeling: confidence 4/5, so close — one frame over by 0.2 ms.
Next: add trace_thread, give trace_tick from execute_cmd, run again.

## Block 1, run 3 (~min 29)
Doing: TRACE reply moved to trace_thread (prio 3); execute_cmd only gives trace_tick and still ACKs immediately.
Expect: frame 941 returns to ~0.6 ms, all 11 checks green.
Result: PASS, 101/101, all 11 checks. p99 0.9 ms, max 1.1 ms. The CAL windows and science passes are now clean, meteo_chk and param_crc still match, science 258/258.
Feeling: confidence 5/5, relieved. Good lab: the report and incident logs pointed at the lock, the one-frame lag, and the heavy TRACE ISR one by one.
BLOCK DONE