# Journal of Darius Stan

## Block 1, run 1 (~min 0)
Skimmed problem.md for the examples and scoring. Too much text about protocols and Zephyr, I get the idea: 11 checks, currently some are red. The code is C, looks weird (locks, k_sem, k_mutex). Just pressed Run on the starter to see the verdict before touching anything.

Expect: probably fails a few like the text says (hk-deadline, hk-latency, dump-log, no-safe-mode).

Result: 48/101. Four red: hk-deadline, hk-latency, dump-log, no-safe-mode. The HK ones start exactly at frame 302 (3.0 s, the CAL) and then never recover; dump-log gets "last flag not set" at 7.0 s and then no HK at all.

Feeling: confidence 2/5, frustration 2/5. 4 of 11 red and the report is huge, but at least the failure times match the CAL and DUMP_LOG.

Asked hint 2: it said the CAL window in meteo.c holds info_lock across the calibration while telemetry and bus_sched are waiting. So the "lock" thing is just a variable that blocks other tasks; the calibration loop inside it is the long part.

Did: in meteo.c I moved the calibration out of info_lock and called it after publishing the snapshot, and moved logbook_add_meteo outside the lock too. It still takes info_lock only around copying the snapshot fields. I did not understand all of the lock stuff yet, just tried what the hint pointed at.

Next: run it and see if the CAL spikes go away.
BLOCK DONE

## Block 2, run 2 (~min 30)
Doing: rerun after moving the CAL work outside info_lock in meteo.c.
Expect: CAL window at 3.0-4.0 s should be fast now; the dump-log deadlock at 7.0 s probably still there.

Result: 66/101, 9 of 11 green! dump-log and no-safe-mode went green just from that. Only hk-deadline/hk-latency left, and only frames 741 (7.5 s, the five TRACEs) and 941 (9.5 s, the last TRACE) are late, by 6.8 ms and 2.0 ms. So trace stuff in the interrupt is blocking the HK.

Feeling: confidence 4/5, happy the report shrank to two lines.

Asked hint 12: it said the handler should only parse bytes and put complete commands in a queue; execute them in an uplink thread at priority 4 so bus_sched stays first. Did that with k_msgq in uplink.c, added uplink_thread and its K_THREAD_DEFINE at prio 4, added its trace name, added a lock around the shared TX frame buffer, changed info_lock to a mutex so bus_sched inherits priority if a low task holds it, and added a spinlock + cached CRC in params.c so PARAM_SET/calibration can't tear what the ACK/HK reads.

Next: run and check all 11 lines.
BLOCK DONE

## Block 3, run 3 (~min 141)
Doing: rerun after moving command handling (including TRACE) to the uplink thread and locking param_crc/info_lock.
Expect: frame 741 and 941 latencies gone, all 11 checks green.

Result: 101/101, all 11 checks pass. HK p99 0.6 ms, max 0.7 ms, no late frames, dump-log and trace green. (First launch of the twin aborted with code 255, second try worked.)

Feeling: confidence 5/5, very relieved. Cool sim, but the C report text was a lot.

Next: done, all green.
BLOCK DONE