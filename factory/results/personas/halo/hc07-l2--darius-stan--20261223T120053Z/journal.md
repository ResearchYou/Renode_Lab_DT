# Journal of Darius Stan

## Block 1 (~min 0)
Ok, Saturday night, hackathon. My team gave me the "easy part" of the balloon firmware. I skimmed problem.md looking for the input/output part; it's mostly protocol tables and timing. Level 2, 11 checks, all must pass. I don't really know C/Zephyr but the tree is already there. I'll just submit it first like an online judge to see the verdict before touching anything.

Doing: nothing yet, run untouched starter.
Expect: probably some red checks, maybe I can see which ones.
Result: 48/101, 7/11. hk-deadline, hk-latency, dump-log, no-safe-mode all red. Missing HK from frame 697 (7.0s DUMP_LOG) and late HK from 302 (3.1s, CAL) and frame 383 (2.x, science). Looks like the same three things keep blocking the SYNC reply.
Doing: read main.c, meteo.c, bus_sched.c, logbook.c, params.c, uplink.c. info_lock was a plain semaphore (no inheritance), CAL ran while holding it, and meteo called logbook while holding info_lock while logbook flush held log_lock and called infobus_publish_seq (opposite order = deadlock at 7.0s). Fixed: info_lock is a mutex, CAL/publish split, volatile seq, logbook releases lock between parts, CRC32 table, cached param CRC, faster Rice bit counting, commands moved from ISR to a worker thread (prio 3), PARAM_SET+ACK atomic under info_lock.
Expect: HK latency should drop under 2ms and dump should finish; maybe command worker order/crc works.
Result: 56/101, 8/11. Huge improvement: dump-log PASS, no-safe-mode PASS, meteo/science/trace PASS. Still red: one late HK frame 607 by 10.8ms, p99 is 0.2ms (nice), max 10.8. uplink fails with HK param_crc mismatch at frames 608 and 618.
Feeling: confused why only one frame and two crc mismatches, around 6.17s. Something blocks the command worker during the burst.
Doing: my CAL function still held params_lock while doing the 64 powf calls, so the command worker (holding info_lock) waited on params_lock and blocked bus_sched. Removed the lock from the CAL loop, keep params_lock only around params_set/persist.
Expect: no 10ms gap, worker drains commands immediately, HK crc matches.
Result: 101/101, all 11 checks PASS. lat p99=0.2ms max=0.2ms. Dump, uplink, science all green.
Feeling: confidence 5/5, relief 5/5. Cool sim, but too much text in problem.md; I mostly guessed from the reports and code comments.
Next: done, going back to the hackathon table.
BLOCK DONE