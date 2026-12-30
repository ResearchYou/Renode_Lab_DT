# Journal of Sofia Martins

## Block 1, start (~min 0)
Read: problem/problem.md, LEVEL.md, firmware/include/halo.h, main.c, bus_sched.c, meteo.c, infobus.c, uplink.c, params.c, logbook.c, telemetry.c, incident b1-cal.txt.

This is level 1. Level 1 fails only `hk-deadline` and `hk-latency`; all other checks should pass already. Note for myself: "HK" = housekeeping (21-byte reply on halobus), "CAL" = calibration, "BC" = trusted bus controller, "FC" = flight computer. The glossary explains these, good. Words I had to look up: p99 = nearest-rank 99th percentile, cdeg = centidegrees, CRC-16 = checksum, mutex vs semaphore, priority inheritance.

Math I see in meteo.c: cal[i] = floor(5474.889 * (216.65 / T)^34.1632 + 0.5) + c, T = 216.65 + 0.25 i. The code computes this with double in the first loop and then repeats it in a verify loop, plus calls params_persist() which does a 4 KiB CRC-32 bit-by-bit. All of it happens inside `k_sem_take(&info_lock)` in meteo_update (through meteo_calibrate). The incident b1-cal.txt shows HK latency jumping from ~0.36 ms to 10 ms (and one 20.6 ms) right after the CAL at 3.0 s, for many frames. My first hypothesis: bus_sched (prio 2) waits on info_lock while meteo (prio 10) holds it doing a ~13 ms CAL, and telemetry (prio 8) can preempt meteo; also a 13 ms critical section alone would miss the 2 ms deadline. info_lock is a k_sem (no priority inheritance), while log_lock is a k_mutex.

Run the untouched starter once to see the report before changing anything.
Expect: hk-deadline and hk-latency fail, others pass.

## Block 1, run 1 (~min 5)
Result of starter run: exactly as the brief said. 10/12 checks pass. `hk-deadline` fails from frame 302 right after CAL at 3.0 s (by 22.7 ms, then about 10.6 ms late forever, and HK 990 missing). `hk-latency`: p99 13.3 ms, max 26.1 ms. Per-window metrics: nominal max 0.649 ms, science1 p99 10.99 ms, CAL 3.0 max 22.7 ms, script max 17.3 ms. b1-cal.txt shows latencies of ~0.36 ms before CAL, then 10.6 ms for every frame after. I see two things: (1) one long block makes the HK task fall one SYNC behind permanently (the SYNC semaphore has limit 1, so extra SYNCs are lost and one frame stays queued); (2) the command burst at 6.5 s delays an HK by ~6.8 ms, because each of the 16 ACKs recomputes CRC-16 over 512 bytes bit by bit inside the interrupt handler.

Changes made (25 typed lines):
- `info_lock` from `k_sem` to `k_mutex` (priority inheritance). This is what the glossary calls priority inversion; I checked all take/give sites.
- Moved the CAL computation (`meteo_calibrate`) and the snapshot model computation (`atmo_pressure_view`, `atmo_temp_cdeg_view`, `halo_meteo_chk`) outside `info_lock`; only the five-field publish is under the lock now.
- `send_hk` copies the snapshot under `info_lock` and reads counters after releasing it.
- `params.c`: cache the `param_crc` value and recompute only at init, PARAM_SET and calibration commit, so an ACK in the ISR reads a 16-bit variable instead of doing 512 byte CRCs.
- `bus_sched_thread`: after waking on `sync_tick`, drain the whole frame queue with `while (bus_sync_take(&frame))`, so one late block cannot leave it permanently one frame behind.

Expect: all 12 checks pass, p99 near the nominal 0.65 ms.

## Block 1, run 2 (~min 10)
Result: all 12 checks pass, 102/102 points. p99 = 0.6 ms, max = 0.7 ms; CAL windows max 0.17-0.56 ms, script max 0.21 ms. HK frames 50-990 each answered once, none over 2.0 ms; science 258/258; uplink 164 CMDs; meteo ok; trace ok. (The run had a different drawn phase from run 1, but the margins are large compared with 1.4/1.8 ms.)
Feeling: confidence 5/5, frustration 1/5. The equations/math part was not the hard part; the hard part was the RTOS vocabulary (priority inheritance, mutex vs semaphore, critical section) and the C plumbing around locks. The glossary in problem.md helped a lot, and the comments in params.c and infobus.c pointed at the lock and lock order.
Next: none for the code; write feedback.

BLOCK DONE