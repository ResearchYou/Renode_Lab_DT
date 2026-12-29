# Hint ladder: stm32f4-multi/halo-priority-clinic

## Hint 1: where to start
Run the untouched starter once and read the failed checks. At level 1 `hk-deadline` and `hk-latency` fail, with late frames in the CAL windows; at level 2 those two fail as well, plus `science`, `uplink`, `dump-log` and `no-safe-mode` (`dump-log` and `no-safe-mode` starting at the DUMP_LOG at 7.0 s). Compare your latency report with `problem/incidents/b1-cal.txt`, `problem/incidents/b2-dump.txt` and `problem/incidents/b3-uplink.txt`, and read `problem/problem.md` before editing any file.

## Hint 2: the CAL symptom
The HK latency report shows frames around 3.0, 3.5 and 4.0 s late by 10-25 ms, and the late frames continue through the science pass. That window is when `meteo` recalibrates while `telemetry` (prio 8) and `bus_sched` (prio 2) are also ready. Look at `firmware/src/meteo.c` where `info_lock` is taken and what happens between taking and giving it.

## Hint 3: the lock is not your only problem
`info_lock` is a `k_sem` in `firmware/src/main.c`, so it has no priority inheritance. Even if you swap it for a `k_mutex`, the frame at 3.0 s can still be late: measure how long `meteo` holds the lock across `meteo_calibrate()` and the snapshot publish. Inheritance only helps if the holder is preemptible or releases the lock quickly.

## Hint 4: why the latency can stay at one frame
After the first CAL stall, later HK frames can still arrive about 10 ms (one frame) late even when the lock is held only briefly. Look at how `sync_tick` is given and taken in `firmware/src/main.c` and `firmware/src/bus_sched.c`: it is a single-count semaphore that keeps only one wake-up, so a SYNC that arrives while `bus_sched` is delayed can be lost. Consider whether the wake-up signal should count pending SYNCs.

## Hint 5: shrink the critical section
The calibration and the model computation do not need the lock; only installing the finished calibration table and storing the snapshot do, each in a short critical section. Look at `firmware/src/infobus.c` and `firmware/src/meteo.c`: the starter updates the published snapshot in place, one field at a time; instead, compute into a local `struct meteo_snapshot`, then store it in one short critical section (or use a double buffer with a sequence counter). Do the same in `firmware/src/bus_sched.c` so it only copies the snapshot under the lock and packs/sends afterward. Keep the field set identical so `meteo_chk` stays valid.

## Hint 6: check the priority assignment
After the snapshot work, rerun and look at `hk-latency` p99 and max. If a CAL still makes HK late, check the thread priorities in `firmware/src/main.c`: `bus_sched` must be above `telemetry` and `meteo`, and no periodic thread may run a multi-millisecond computation at a priority above `bus_sched`. Look at which thread is running during the worst window in the trace.

## Hint 7: don't break consistency while fixing latency
Removing the lock around the starter's in-place, field-by-field update risks an HK read catching a half-published snapshot and failing `hk-consistent`; compute into a local snapshot and store it in one step instead. Keep `info_lock` around that step: a struct copy is several memory writes, an interrupt can arrive between two of them, and a higher-priority reader would then see a mix. A bench run may never hit that moment, so passing without the lock proves nothing. A cached HK that does not echo the SYNC frame fails the deadline check. Hold `info_lock` around the copy on the reader's side too and keep the HK answering the SYNC frame number it was given. The checks to watch are `hk-consistent` and `meteo-fresh`; they must stay PASS when `hk-deadline` passes.

## Hint 8: verify all of level 1
Run the tests again and read every check line, not only the two that failed. Level 1 has no DUMP_LOG and runs the command script at 6.5 s (10 blocks of 16 NOP commands; the level 1 starter's 164 CMDs are the 160 script commands, the 3 CALs and the TRACE request), so `uplink`, `dump-log` and `no-safe-mode` should pass on the untouched starter. If the CAL windows and science pass are clean but HK frames near 6.5 s are late, read hints 11 to 13. If you changed priorities or yields, confirm `science` still returns all blocks within its size and latency bounds.

# Level 2

## Hint 9: the dump symptom
At level 2 the HKs stop after the DUMP_LOG request at 7.0 s, and `dump-log` and `no-safe-mode` fail. `science` loses its late pass-2 blocks too, and `uplink` fails with them: the CAL at 8.5 s is acked but its table is never installed, so later ACKs carry an old `param_crc`. Read `problem/incidents/b2-dump.txt`: the log parts start at 7.00 s (part 0) and 7.04 s (part 1), the last HK is frame 696 at 7.06 s, then the SYNCs get no HK. Look at `logbook_flush()` in `firmware/src/logbook.c`, because a flush runs about 120 ms while `meteo` ticks every 100 ms.

## Hint 10: find the lock cycle
`logbook_flush()` holds `log_lock` and calls `infobus_publish_seq()` per entry, which takes `info_lock`; `meteo` holds `info_lock` and calls `logbook_add_*()`, which takes `log_lock`. Draw the two lock orders and decide on one order: never take `info_lock` while holding `log_lock`. Copy the ring under `log_lock`, then read the meteo tag and format outside it, or copy the tag before taking `log_lock`.

## Hint 11: the command script symptom
With the deadlock fixed, the command script at 6.5 s still pushes HK past its limits: 16 commands arrive back to back (about 41 us apart, within 0.7 ms), and when each one is executed in the interrupt handler, `bus_sched` cannot run until the whole block is done; the late HK frames are near 6.5 s (around frames 642-650). `problem/incidents/b3-uplink.txt` (level 2 only) shows late HKs during a command script. Look at what runs in `firmware/src/uplink.c` in the halolink RX ISR (`execute_cmd`, `send_trace`, `uplink_send_ack`): every ACK calls `params_crc()` in `firmware/src/params.c`, which recomputes the 512-byte CRC-16 over the parameter and calibration tables on demand in the ISR.

## Hint 12: defer ISR work to a thread
The handler should only feed the byte parser and enqueue complete frames, not execute commands. Use a `k_msgq` (or ring buffer) from the ISR, sized for the 16 commands that can arrive before the thread runs, then add an `uplink` thread that pops frames, parses and executes them, and sends the ACK. Pick its priority below `bus_sched` (prio 2) and above `telemetry`, for example priority 4, so housekeeping stays first but ACKs still finish within 50 ms. Check `firmware/src/trace.c` thread names if you add a thread.

## Hint 13: keep ACK and parameter CRC ordering
The ACK must carry the `param_crc` after the command has executed (a CAL's ACK may carry the table before or after the calibration, but every HK more than 250 ms after it must carry the new calibration table); `uplink` checks the ACK `param_crc` against the parameter and calibration tables up to and including its own command, and the HK `param_crc` and `cmd_count` against every command whose ACK reached the BC before the SYNC, and none the BC had not sent when the HK arrived. If you move execution to the uplink thread, send the ACK after the state change, not before. An HK sent between the state change and the ACK may already carry the new table; an HK sent after the ACK must. Check `uplink` and `hk-deadline` together after the change.

## Hint 14: the command path also interacts with the lock
Once `uplink` is a thread, it calls `logbook_add_cmd()` and may block on `log_lock`. If a DUMP_LOG deadlock is still present, the blocked uplink thread stops taking frames from its queue: later science frames and TRACE requests wait behind it and TRACE stops answering. Make sure the single lock order from Hint 10 applies to the new uplink thread as well, and that the uplink thread does not run at a priority above `bus_sched`.

## Hint 15: verify level 2 end to end
Rerun at level 2 and read every check line and window. The reference passes all 12 checks: HK p99 about 0.6 ms and max about 0.7 ms, zero late and zero missing frames in every window, all 258 science blocks, 176 CMDs acked once in order and both DUMP_LOGs completing. Watch `hk-consistent`, `meteo-fresh`, `science`, `uplink`, `dump-log`, `no-safe-mode` and `trace` after each change, and keep the report windows in view while you work.