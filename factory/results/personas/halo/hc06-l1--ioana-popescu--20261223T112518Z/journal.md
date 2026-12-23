# Journal of Ioana Popescu

## Block 1, min 0-20

Read the problem statement once from top to bottom. HALO-7 flight computer, three concurrency faults. I know C and a little Arduino, but Zephyr threads, locks, CRC and priority stuff are mostly new to me (I know UART was mentioned in a lecture, that's all).

I read `halo.h` and `main.c`, then `bus_sched.c`, `meteo.c`, `infobus.c`, `log_share.h`. The threads: bus_sched prio 2, uplink ISR, telemetry prio 8, meteo prio 10, logbook prio 12.

Something I notice as a C student: `info_lock` is a `K_SEM`, not a mutex (`K_MUTEX_DEFINE(log_lock)` is a mutex). A semaphore doesn't give priority inheritance, the problem glossary even says that. And `meteo_update` holds `info_lock` during `meteo_calibrate`, which does 64 pow() calls plus persist and logbook — that looks long. `send_hk` also takes `info_lock`. And `meteo_thread`... wait, comment in infobus says logbook_flush holds log_lock and takes info_lock, while meteo takes info_lock and calls logbook_add_*(which may take log_lock)? Maybe a lock order problem too. I'll look more after the first run.

Running the untouched starter once to see the failed checks, like the problem says.

## Block 1, run 2 (~min 25)
Result of starter run: 66/101. HK late from frame 302 (~3.0 s, the first CAL) by 10.4 ms, and stays late through the science pass; p99 11.1 ms, max 24.0 ms. All other checks pass. So the problem is clearly around CAL/met
eo and sleep.

What I changed (~25 lines): `info_lock` is a semaphore and the glossary says semaphores have no priority inheritance. I changed it to `K_MUTEX_DEFINE(info_lock)` (in main.c and log_share.h, and fixed the uses in infobus.c, bus_sched.c, meteo.c). I also shrank the critical sections: meteo_calibrate() and logbook_add_meteo() now run outside info_lock; only the snapshot publish takes it. In send_hk only the snapshot copy takes it; params_crc, backlog and cmd_count are read after unlocking.
I also noticed the Kconfig comment talks about a logbook lock-order deadlock and command execution in the ISR, for level 2. I'll get to those after this.

Expect: HK latency drops when CAL happens, because bus_sched no longer waits behind a long critical section without inheritance. Might still see spikes during CAL if the meteo thread itself doesn't publish in time, but let's see.

Result: 101/101, all 11 checks pass! hk-deadline frames 50-999 all within 2 ms, p99 0.6 ms, max 1.1 ms. science 258/258, uplink 16/16. The semaphore without priority inheritance really was the issue (and holding info_lock during pow() calibration made it worse). I'm honestly relieved — I thought this would take all lab.
Feeling: confidence 4/5, frustration 1/5.

BLOCK DONE