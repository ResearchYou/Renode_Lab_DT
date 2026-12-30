# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md and the thread table in main.c, then ran the untouched starter (run 1).
Result: build/boot/meteo/trace pass; hk-deadline and hk-latency fail, first late HK at frame 302 right after CAL at 3.0 s (22.7 ms), and later frames 692+ missing completely. science misses 25 blocks, uplink fails on id 176 (old param_crc 4cbf, want fecd, the 8.5 s CAL), dump-log broken, no-safe-mode fails at frame 692.
Feeling: confidence 2/5, anxiety 3/5. Of course it's concurrency, nu inteleg inca tot.
Diagnosis: meteo_update holds info_lock during the whole 13 ms calibration and snapshot compute, so bus_sched (prio 2) waits on a semaphore held by meteo (prio 10) that telemetry (prio 8) keeps preempting. I changed info_lock to a k_mutex (priority inheritance), shortened meteo_update's critical section to just the publish, and moved the CAL/calibration and snapshot math outside the lock. I also call logbook_add_meteo after releasing info_lock. (source: problem.md "Priority inversion"/"Critical section", meteo.c comments)
Expect: CAL windows no longer block HK; the deadlock at DUMP_LOG may still remain.
Next: run and see if hk-deadline/hk-latency improve, then look at logbook/uplink.
BLOCK DONE

## Block 2 (~min 20-40)
Ran again after the lock/critical-section fix (run 2). Result: huge progress — science, uplink, dump-log and no-safe-mode all turned green, and CAL windows dropped from ~24 ms to 0.6 ms. Only hk-deadline/hk-latency still fail, now just 6.8 ms late around the command script at 6.5 s (frames 642-646). So the deadlock was fixed by moving logbook_add_meteo outside info_lock, and the remaining late HK is the receive ISR doing command work (logbook+ACK+param CRC) for up to 16 commands back-to-back.
Feeling: confidence 4/5, relief 4/5. Aproape gata.
Next: defer command execution from the ISR to a thread (source: hint topic "defer ISR work to a thread" / problem.md says uplink RX handler is an interrupt). Added a k_msgq and an uplink_cmd_thread at priority 3 (below bus_sched 2, above telemetry 8), ISR only enqueues the command.
Expect: HK thread preempts command work; ACKs still within 50 ms because command thread drains in the gaps.
Ran (run 3): all 12 checks PASS, 102/102 points, HK p99 0.7 ms max 0.7 ms. Done!
BLOCK DONE

