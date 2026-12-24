# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md and LEVEL.md (level 2), renode README, and the files the statement points to: main.c, bus_sched.c, meteo.c, infobus.c, log_share.h, uplink.c, logbook.c, params.c, telemetry.c, halo.h.
It is a lot. I understand the frames and the CRC from the statement, and I see threads with priorities and locks, but honestly I am not sure yet which lock causes the HK lateness. There is no TODO in the code.
Plan: run the untouched starter first like the statement says, look at the failed check lines and the latency report.

## Block 1, run 1 (~min 6)
Did: ran the untouched starter (run-twin).
Result: 48/101, 7/11 checks. Failed: hk-deadline (late from frame 302 at 3.1 s, missing from 697 at 7.0 s), hk-latency (p99 14.8 ms max 24.7 ms), dump-log (last flag missing at 7.0 s, no part at 8.6 s), no-safe-mode.
Read the three incident files like the statement suggests. b1-cal: frames 302-313 arrive 10-22 ms late right when CAL at 3.0 s is serviced at 3.1 s. b2-dump: after DUMP_LOG at 7.0 s part 0 and part 1 go out, then no HK at all from frame 698. b3-uplink: ACKs around the 6.0 s burst are 30 ms after? no, ack at 6000663 for cmd at 6000022 = ~640 us, ACK limit is 50 ms so ok; HK latency grows with the burst.
Feeling: confidence 2/5, frustration 3/5. The CAL timing matches meteo.c: meteo_update takes info_lock and then calls meteo_calibrate while holding it, and the comment says it is 13 ms of CPU (22-31 ms with telemetry preemption). bus_sched needs the same info_lock to build HK. So I will compute the calibration table BEFORE taking info_lock, and only hold the lock for the publish.

## Block 1, run 2 (~min 18)
Changed meteo.c: moved the cal_tick check and meteo_calibrate() call before k_sem_take(&info_lock), so the 13 ms table build runs without the lock. Only the snapshot publish is under info_lock now (the cal commit buffer swap already uses two buffers, so readers never see half a table).
Expect: frames 302-313 at 3.1 s should be on time now; probably still fails at the 6.0 s burst and DUMP_LOG at 7.0 s.

## Block 1, run 2 result (~min 21)
Result: hk latency dropped from p99 14.8 ms max 24.7 ms to p99 1.0 ms max 1.1 ms, and the 3.1 s CAL frames are no longer listed late! But still 4 checks fail: missing HK from frame 697 at 7.0 s, dump-log, no-safe-mode, and hk-latency still says FAIL at p99=1.0 (maybe it is just over 1.0 ms, or only counted 696 HK).
Feeling: confidence 3/5, CAL fix worked. Confusion: all HK stop right after DUMP_LOG at 7.0 s, and the last logged words in b2 were log part 0 and part 1, then nothing.
Next: I looked at logbook_flush and logbook_format: flush holds log_lock and logbook_format calls infobus_publish_seq() which takes info_lock. meteo_update held info_lock and called logbook_add_meteo() -> logbook_put() which takes log_lock. That is a lock cycle (log_lock -> info_lock vs info_lock -> log_lock). Fix: call logbook_add_meteo after releasing info_lock, and release log_lock during the 40 ms sleep between LOG parts so nobody waits 120 ms for it.

## Block 1, run 3 (~min 28)
Changed: main.c/meteo.c moved logbook_add_meteo after k_sem_give(info_lock); logbook.c now locks log_lock only while formatting one part, unlocks before send and k_msleep.
Expect: deadlock at 7.0 s gone, dump-log passes, HK continue after 7.0 s. Not sure hk-latency p99 will go under the threshold; maybe still fails during the 6.0 s command burst.

## Block 1, run 3 result (~min 30)
Result: 66/101, 9/11 checks! dump-log and no-safe-mode now PASS, all HK present (990/990). Only hk-deadline and hk-latency fail: late frame 741 by 6.8 ms (at 7.5 s, the TRACE requests) and 941 by 2.0 ms (TRACE at 9.5 s). p99 is 1.009 ms, just over 1.0 (nominal max 0.649, science1 and burst ~1.01).
Feeling: confidence 4/5, much better, but tired and it took the whole block. The p99 1.009 is so close, of.
Reading: TRACE is sent directly from the uplink interrupt handler (send_trace builds 513 bytes in the ISR), and send_hk still calls params_crc() while holding info_lock. Next block: defer CMD work out of ISR to a thread; make HK faster.
Next: get hints? I have two failed runs on the same HK error now (run 2 and run 3), so next block I can ask a hint. I will look at the code first.
BLOCK DONE

## Block 2, start (~min 31)
Took hint 12 (defer ISR work to a thread): the handler should only parse bytes and enqueue complete frames, then an `uplink` thread pops, parses, executes and sends ACK, priority below bus_sched(2) and above telemetry(8), e.g. 4, and add its name to trace.c.
That explains both the 7.5s TRACE late frame (send_trace runs in the uplink ISR) and probably the burst. I will also:
- make params_crc() return a cached CRC recomputed when params_set or cal_commit changes the tables, because send_hk spends most of its 1 ms computing it and p99 is 1.009 ms;
- copy the meteo snapshot under info_lock and read counters/CRC after unlocking.
Plan: k_msgq in uplink.c, K_THREAD_DEFINE uplink_tid prio 4 in main.c, trace.c name table entry, serialise halolink_send frame building with a mutex because now ACK/TRACE/LOG are built from threads.

## Block 2, run 4 (~min 44)
Changed: uplink.c now has K_MSGQ_DEFINE uplink_q and uplink_thread(); handle_frame only k_msgq_put(&uplink_q,&m,K_NO_WAIT) for CMD, uplink_thread does k_msgq_get then execute_cmd. Added uplink_tid prio 4 in main.c and its name in trace.c table. halolink_send uses tx_frame_mutex around the shared non-ISR frame buffer. params.c caches params_crc_cache (recomputed in params_init, params_set, params_cal_commit). send_hk only copies the snapshot under info_lock, reads counters and CRC after unlocking.
Expect: TRACE at 7.5s and 9.5s no longer delay HK; p99 under 1.0 ms because HK CRC is now a cached read. Risk: I hope ACKs still come in order and within 50 ms with prio 4.

## Block 2, run 4 result (~min 52)
Result: 101/101, all 11 checks PASS! HK p99 0.6 ms max 0.7 ms, 990/990 HK, no missed HK, all 258 science blocks, 135 commands acked, both DUMP_LOGs and TRACE all pass.
Feeling: confidence 5/5, very relieved. The main things I learned: lock cycles between two mutexes/semaphores (logbook_flush held log_lock and called infobus_publish_seq which took info_lock, while meteo held info_lock and called logbook_add_meteo which took log_lock), long work (CAL, params CRC, TRACE) should not run inside a lock or an ISR, and the layout of the fix was: (1) CAL table built outside info_lock, (2) meteo calls logbook_add_meteo after releasing info_lock and logbook_flush releases log_lock between parts, (3) CMD execution moved out of the halolink ISR into an uplink thread via k_msgq priority 4, (4) params_crc cached, (5) send_hk only holds info_lock for the snapshot copy.
I used 1 hint (hint 12). The hint was clear once I already understood the symptom; maybe the hint ladder is a bit long before getting to the ISR/thread one, but the incident files helped a lot.
BLOCK DONE