# Journal of Ana Georgescu

## Block 1 (~min 0-40)
Doing: read problem.md once, then quakenet.h, main.c, quakenet.c and the host tests. Note: renode/run_metrics.resc and run_test.resc are RP2040/Pico leftovers (pico board, sysbus.sio, /workspace/build/firmware.elf), not the STM32F4 QuakeNet twin — I will ignore them and use the provided run command.
Implemented all five TODO groups in one pass:
- TODO 1: accel_isr drains FIFO while COUNT>0, reads X/Y/Z, Z/1000 to mg, timestamps from sample_index grid, ring full check, k_sem_give.
- TODO 2: 8-beacon least-squares fit of offset vs local time, anchor at latest beacon, drift_ppm_x1000 stored as -d*1e9 (fast crystal negative per header), holdover linear in local time.
- TODO 3: STA/LTA 50/1000 sliding energies, no compare before n>=1000 or lta<=1e-4, 51 consecutive samples >=4.0 to confirm, pick_n = pending_n-25, rearm below 1.5.
- TODO 5: 500-sample circular mean/variance, rms_mg deviation RMS, ok = rms>=0.05 mg.
- TODO 6: serve_slot sleeps to slot_start+TX_AT_US, checks window, PICK first then HEARTBEAT in same call; qn_retx state machine max 3 retransmits, ignores beacon for own superframe, same seq.
Expect: host suite passes. Result: check says 43 checks, 0 failed, ALL PASS. Typed 159 lines this block (over pace, block charged ~40 min) — should have split it across two blocks, but the code was short enough to hold in my head.
Feeling: confidence 4/5, frustration 1/5 (only the template renode files are confusing).
Next: run the twin and look at TDMA/sync/health/picks; main risks I see are the HEARTBEAT predicted-time accuracy when a PICK shares the slot, and whether the holdover anchor/rounding stays inside 2 ms.
BLOCK DONE

## Block 2, before run 1 (~min 40)
Doing: no code change this block yet; running the twin on the all-TODOs implementation from block 1.
Expect: build + native-tests pass, network run completes. I expect most radio checks to pass if my sync/retx interpretation matches; watch heartbeat start times, holdover during the 8 s beacon gap, sensor-health RMS at S3 (truck), and any false PICK from S3/S5. Also curious whether the heartbeat timestamp in a PICK+HEARTBEAT slot lands within 2 ms.
Result: all judged checks PASS on run 1, 21/21; station-audit not run (audit only). Host suite 117/117. Seed 3956129267. Heartbeats 22 per station, sync max error 360 us (194 us in 8 s beacon gap), first-byte TDMA start 2180..3381 us into slot (limit 5400), all 5 working stations picked within 39.6..73.2 ms, dead sensor S2 correctly flat, no false pick from S3 truck or S5 pump, S4 collided PICK retransmitted once (sent 4 times), S1/S3 retransmitted twice and acknowledged on the last try. Detector bench 6 picks on 8 traces (two disturbance-only, as expected).
Mentor/realism notes:
- Emulated radio: air time is charged but bytes are not paced/interleaved in real time; the "both frames arrive in a 28 ms slot" exception would be impossible on a real 9600-baud half-duplex radio (second frame would start 13.5 ms after the first and run past the 20 ms slot). Worth explaining to students.
- Renode template scripts in renode/ are RP2040/Pico leftovers and do not match the STM32F4 QuakeNet machine; misleading for anyone who opens them.
- The host suite and bench share the exact rule, so a student can pass without understanding group delay; evidence fields help.
- The whole core lab is small for 75+ minutes if the student knows Zephyr/C: ~160 lines. Scaffolding is clear and TODOs are well isolated.
Feeling: confidence 5/5, satisfaction high; clean pass, nothing suspicious in the log.
BLOCK DONE

