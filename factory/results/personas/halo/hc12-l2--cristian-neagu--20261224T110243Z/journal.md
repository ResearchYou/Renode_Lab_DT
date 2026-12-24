# Journal — Cristian Neagu

## Block 1, start (~min 0)
Just sat down at the hackathon, 2am, want leaderboard points. Skimmed problem.md and the starter. It's a Zephyr thing with threads and locks — looks like a concurrency problem, not my usual TS/Go but whatever. Grabbing a quick baseline run of the untouched starter before changing anything so I can see what's red.

## Block 1, run 1 (baseline, ~min 5)
Result: build/boot/science/uplink/trace green; hk-deadline, hk-latency, dump-log, no-safe-mode red. Late HKs start exactly at frame 302 (~3.02 s, first CAL) and never recover, then everything goes missing after 7.0 s (DUMP_LOG).
Read the code: meteo_update holds info_lock during the 13 ms CAL build and calls logbook_add_meteo (takes log_lock) while holding it; logbook_flush holds log_lock and calls infobus_publish_seq (takes info_lock) — classic ABBA deadlock at DUMP_LOG. Also the cal_tick branch calls k_sem_give when the take failed, re-arming CAL every other 100 ms forever (source: firmware/src/meteo.c lines 91-100). That's why latency stays at one frame after the first CAL.
Feeling: confidence 3/5, mild annoyance. 2am and already found two bugs by reading, not bad.

## Block 1, run 2 (~min 15)
Doing: moved CAL build (and params_persist) outside info_lock; publish snapshot in one short locked step; call logbook_add_meteo after releasing info_lock; only give cal_tick back when we actually took it and boundary not reached; logbook_flush takes log_lock per part and releases it across the 40 ms sleep so ISR logbook_add_cmd isn't blocked and meteo isn't stalled on log_lock.
Expect: hk-deadline/latency recover after CAL, dump-log gets all 3 parts, no deadlock at 7 s.
Result: 9/11, score 66. Only late HKs: frame 741 by 6.8 ms and frame 941 by 2.0 ms. 741 is ~7.5 s — the TRACE burst; 941 is the 9.5 s TRACE. So send_trace() in the RX ISR (513-byte frame + bitwise CRC, 5 in a row) blocks bus_sched. Everything else, including dump-log and all 990 HKs, is green.
Feeling: confidence 4/5, kind of hyped, almost there. This is literally blocking on a big loop in the ISR, easy fix.

## Block 1, run 3 (~min 27)
Doing: added trace_thread (prio 5, above workers below bus_sched), TRACE command just gives trace_tick (max 16 so 5 burst traces aren't coalesced), send_trace runs there.
Expect: all 11 green, or at least the two TRACE spikes gone.
Result: frame 941 gone, but frame 741 still late 2.6 ms (down from 6.8). That's the five TRACE commands landing together at 7.4995 s; each execute_cmd in the ISR calls params_crc(), which recomputes CRC-16 over 512 bytes bit-by-bit every time — 5x in one ISR drain. HK send_hk also recomputes it every 10 ms for nothing.
Feeling: confidence 4/5, slightly annoyed I didn't spot the hot CRC recompute earlier. Caching it is a two-minute change.

## Block 1, run 4 (~min 45)
Doing: cached params_crc behind a spinlock, invalidated on params_set and cal_commit. Now the 5 TRACE ACKs in the ISR do a cached lookup instead of 512-byte CRC each.
Expect: frame 741 under 1.8 ms, all 11 pass.
Result: 101/101, all 11 green. p99 0.6 ms max 0.7 ms; frames 50-999 all within 2 ms; dump-log both fine; 258/258 science. Took 4 runs, well under budget.
Feeling: confidence 5/5, very happy, got the points. Honestly the loop was fast — run takes a few minutes, and the report lines point straight at the failing frames. Biggest UX annoyance: the starter has no TODOs and the real bug in cal_tick (giving the semaphore back when take failed) is easy to miss reading; also params_crc recomputing on every ACK/HK was hidden until the 5 TRACE burst. Renode run taking 2-4 min is rough at 2am but fine.

BLOCK DONE