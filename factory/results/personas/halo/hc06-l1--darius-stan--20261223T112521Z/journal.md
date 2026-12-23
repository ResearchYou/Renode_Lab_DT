# Journal of Darius Stan

## Block 1, run 1 (~min 5)
Did the first submit without touching anything, like Codeforces. Verdict: 9/11, 66 points. Only hk-deadline and hk-latency red, late HK from frame 302 (~3.0 s) and through the science pass. So the problem is the periodic HK thread being stuck waiting (source: report + problem.md "Current threads and priorities"). Looked at main.c: info_lock is a k_sem, so no priority inheritance. meteo holds it during the whole 5 ms CAL and during model math. Changed it to a k_mutex and moved CAL + model math outside the lock so the lock is held only to publish the snapshot (source: main.c, bus_sched.c, meteo.c). Also moved logbook_add_meteo outside info_lock to avoid lock-order stuff later.
Expect: bus_sched no longer waits behind meteo/telemetry, all 11 green.
Feeling: confidence 4/5, frustration 1/5. Semnele astea cu lock-uri sunt ca deadlock-ul in Python, doar ca aici sta un thread intreg.

## Block 1, run 2 (~min 15)
Result: 101/101, 11/11 checks green. p99 0.6 ms, max 1.1 ms, 990/990 HK ok, science 258/258, uplink 16/16. Done in two submits.
Feeling: confidence 5/5, frustration 1/5. Cool sim, dar mult text.

BLOCK DONE