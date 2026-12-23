# Journal of Cristian Neagu

## Block 1, run 1 (~min 3)
Done: skimmed problem.md and main.c/bus_sched.c/meteo.c/uplink.c/logbook.c. Looks like the classic stuff: big lock held during CAL, log lock held during flush, PARAM_SET persist CRC-32 in ISR on every command. Going to run the starter once to see the red checks and then start patching the easy wins.
Expect: hk-deadline and hk-latency red, plus dump-log/no-safe-mode at level 2.
Result: exactly that, 48/101. HK lat 12.2ms p99, missing HKs after dump at 7s forever. Looked at incidents: CAL holds info_lock for the whole calibration; logbook flush holds log_lock while sleeping/sending and calls infobus_publish_seq (takes info_lock) -> lock inversion with meteo (info_lock then log_lock); bus_sched leaves a permanent 1-frame lag after a stall; PARAM_SET persist CRC-32 bitwise in ISR ~0.5ms per command.

## Block 1, run 2 (~min 18)
Doing: changed info_lock to a mutex, moved CAL and publish apart so meteo_calibrate runs outside info_lock and publish holds only the copy. logbook_flush now snapshots the ring under log_lock and releases it before formatting/sending, formatting from the snapshot. bus_sched drains all queued SYNC frames per wake instead of one. Table-driven CRC-32 for params_persist.
Expect: HK late frames gone, dump-log completes, no safe mode.
Feeling: confidence 3/5, frustration 2/5. Quick fixes, let's see if I missed something.
Result: 101/101, all 11 green. p99 0.6ms max 1.1ms, 990/990 HK, dump-log ok, science 258/258. Done in 2 runs.
Feeling: hyped, 5/5 confidence, 1/5 frustration. Back to the pizza.
BLOCK DONE

