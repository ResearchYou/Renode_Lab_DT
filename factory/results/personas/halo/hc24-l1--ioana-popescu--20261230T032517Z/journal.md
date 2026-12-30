# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once top to bottom, then main.c, bus_sched.c, meteo.c, infobus.c, incidents/b1-cal.txt. Level 1, three CAL windows at 3.0/3.5/4.0 s, command script, science passes. Starter fails hk-deadline and hk-latency. From the incident, HK latency goes to 10-20 ms after the CAL at 3.0 s. In meteo.c the CAL loop runs with info_lock held for ~13 ms and it does two loops with pow() every point plus params_persist. bus_sched waits on info_lock using k_sem_take (no priority inheritance), and meteo is prio 10 while telemetry is 8. I should run the starter once first to see the actual checks.

## Block 1, run 1 (~min 5)
Doing: ran the untouched starter.
Result: 10/12 pass, score 67/102. Fails hk-deadline and hk-latency: late frames start at 302 (3.11 s) right at the CAL request at 3.0 s; p99=13.3 ms, max=26.1 ms. Science, uplink, consistency, freshness all pass.
Feeling: confidence 2/5, frustration 3/5. The incident file matches exactly: the HK stalls around CAL. In meteo.c the CAL rebuild runs inside info_lock and bus_sched uses k_sem_take (no priority inheritance), plus telemetry (prio 8) preempts meteo (prio 10) while it holds the lock. So HK waits 10-20 ms for a lock held during a long computation. Nu inteleg de ce e nevoie de 13 ms doar pentru 64 de puncte, dar probabil pow() e scump.
Next: read params.c and uplink/telemetry to see what the lock protects, then shorten the time info_lock is held around CAL. Probably compute the table into a temporary buffer outside the lock, then swap it in under the lock. Block 1 is used up.

## Block 2, run 2 (~min 25)
Doing: read params.c, uplink.c, telemetry.c, logbook.c. params.c already has cal_staging and a double-buffer swap in params_cal_commit, and its comment says the starter builds the table with info_lock held while the reference builds it outside. So in meteo.c I moved the whole CAL work (build + verify + persist) out of info_lock, and only take info_lock around params_cal_commit. I also compute the snapshot values before taking info_lock and hold it only while publishing the fields. Expected: HK no longer waits ~13 ms for CAL; hk-deadline and hk-latency should go green.
Result: running now.
Feeling: confidence 3/5. The comment in params.c basically told me the intended split, but I'm not 100% sure the priority inversion with the semaphore is fully gone because info_lock is still a k_sem.
Next: run-twin and read all 11 lines.

## Block 2, run 3 (~min 35)
Result of run 2: CAL latency is fixed! cal windows max went from 22.7/24.4/26.1 ms to 0.57-0.68 ms, p99 0.69 ms. Now ONLY the command script at 6.5 s is late: frames 643-647 by 6.8, 5.8, 4.8, 3.8, 2.8 ms, max 6.8 ms. Science, uplink, all else pass.
Feeling: confidence 3/5, but at least the next bug is clearly different. From bc_evidence.log, commands 1-16 all arrive within 0.7 ms and all 16 ACKs come out together at 6.508 s, so the halolink ISR spends ~6.8 ms executing the whole block of NOPs and bus_sched (prio 2) cannot run during an ISR. I also see every NOP ACK calls params_crc(), which runs CRC over 512 table bytes bit by bit, so 16 ACKs recompute the same CRC 16 times. Since the tables do not change during the script, I added a cached CRC in params.c, invalidated in params_init, params_set and params_cal_commit.
Expect: ISR much shorter, HK stays under 2 ms through the script.

## Block 2, run 3 result (~min 40)
Result: ALL 12 CHECKS PASS, score 102/102! HK p99 0.6 ms, max 0.7 ms. Script-window max dropped from 6.8 ms to 0.213 ms. CAL windows now ~0.56-0.68 ms. Science 258/258, uplink 164/164, meteo consistent and fresh, no safe mode, trace ok.
Feeling: confidence 5/5, relieved. That was two quite separate problems: CAL running under the snapshot lock (fixed by building the table in staging outside the lock, only committing under it), and params_crc being recomputed 16 times in the RX ISR for the script (fixed by caching it and invalidating on table changes). I now understand priority inversion/inheritance a bit better, and why long work inside a lock or an ISR hurts the 2 ms HK deadline.
Next: done, lab passed before the two hours were up.

