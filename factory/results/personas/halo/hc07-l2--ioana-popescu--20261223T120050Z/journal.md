# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom once, then the files it points to: main.c, bus_sched.c, meteo.c, infobus.c, logbook.c, uplink.c, params.c. I do not really know Zephyr, but the comments explain a lot. Ran the untouched starter (run 1). Result: 7/11 checks pass, 48/101. Science, meteo, uplink and trace pass. Fails hk-deadline, hk-latency (p99 12.2 ms, max 24 ms), dump-log and no-safe-mode. First late HK is frame 302 at ~3.0 s, that is the CAL window. Then from frame 303 every frame is ~10.4 ms late, which looks like the science pass at 3.0? Actually science pass 1 is 0.5-1.9, pass 2 is 2.0-6.0. So CAL starts at 3.0 and then telemetry preempts meteo while meteo still holds info_lock.
Feeling: confidence 2/5, a bit overwhelmed by the lock stuff. My guess: info_lock is a plain semaphore, no priority inheritance, and it is held during CAL and during the model computation. Also logbook_flush takes log_lock then info_lock while meteo takes info_lock then log_lock (deadlock at DUMP_LOG?). And uplink runs PARAM_SET + 4KB CRC in the interrupt.
Next: change info_lock to a mutex and shrink meteo's critical section, run again.

## Block 1, run 2 (~min 12)
Doing: info_lock is now a k_mutex (source: my guess from the glossary about priority inheritance). In meteo.c I moved CAL and the model evaluation out of info_lock and only lock around infobus_publish_locked, and call logbook_add_meteo after unlocking (I noticed logbook takes log_lock then info_lock, so this also avoids the opposite lock order). In bus_sched and infobus I changed take/give to mutex lock/unlock.
Expect: late HK frames around 3.0 s (CAL) and during science pass 2 should disappear; dump-log may still fail.
Feeling: nervous about touching 4 files, confidence 2/5.
Result: all 11 checks PASS, 101/101! hk-latency n=990 p99=0.6 ms max=1.1 ms. dump-log and no-safe-mode also pass now. I expected dump-log to still fail, but removing the nested lock order (meteo logged outside info_lock) broke the deadlock. The uplink check also passed without touching uplink.c (135 CMD acked once, in order, param_crc matches). I am surprised it worked on the second run. Do not really understand why PARAM_SET in the ISR was not a problem in this run, maybe the 4KB CRC-32 finished just under the 2 ms deadline? I should keep that in mind for the exam.
Feeling: confidence 4/5, relieved but a bit suspicious that it was this easy.
Next: write feedback, session done.
BLOCK DONE

