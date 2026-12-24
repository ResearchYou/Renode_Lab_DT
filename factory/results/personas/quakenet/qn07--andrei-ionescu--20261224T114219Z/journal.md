# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, quakenet.c, quakenet.h), then skimmed problem.md. Classic Zephyr vendor lockdown: hardcoded device tree, Kconfig, no HAL names I recognise, but the frame/CRC and biquads are already written so at least the boring part is done. Network is a TDMA superframe, beacon every 200 ms gives network time and ACK bitmap. I know how to do this from CAN time-triggered slots and FreeRTOS; no need for hints.

Plan: write all the missing pieces in one go: ISR drains FIFO and tags samples on the 10 ms grid, least-squares offset+drift over 8 beacons for sync, STA/LTA with the 51-sample confirmation rule, deviation RMS for health, and ACK-driven retransmit + slot sender. Then run `check` on the host tests, then `run-twin`. Expect the host gate to pass; if it doesn't it will be a silly detail, not the design.

## Block 1, after check (~min 40)
Did: implemented TODO 1 (ISR drains COUNT loop, tags sample k at accel_start + (k+1)*10 ms, ring full check, sem give), TODO 2 (8-beacon least-squares fit of offset vs local, drift stored as x1000 ppm, holdover in qn_sync_net_now), TODO 3 (STA/LTA 50/1000, 51 consecutive samples >= 4.0 to confirm, pick = pending_n - 25, rearm below 1.5), TODO 5 (windowed deviation RMS, unhealthy below 0.05 mg) and TODO 6 (serve_slot waits for slot network time, checks deadline, sends PICK then HEARTBEAT every 10th sf; retx state machine with max 3 retries, same seq).
Result: `check` says 30 checks, 0 failed, ALL PASS. First try. Good.
Feeling: confidence 5/5, frustration 1/5 (only the weird Zephyr layout and no HAL). The host tests do not prove the radio timing though.
Next: `run-twin` next block and see if the twin agrees with my logic; watch heartbeat sync and S4 retransmit.
BLOCK DONE

## Block 2, before run 1 (~min 58)
Doing: no code change, just `run-twin` on what passed the host tests.
Expect: build OK, heartbeat-rate / sync-accuracy / sensor-health / pick-accuracy / retransmit should be green if the slot timing and clock model match n7. Maybe a timing margin issue on S2 or S4.
Feeling: confidence 4/5. Curious whether Renode's radio behaves like the hub in the spec.

## Block 2, after run 1 (~min 64)
Result: 10/11. heartbeat-rate, sync-accuracy (p95 281 us, max 294 us), pick-accuracy, no-false-pick and retransmit all PASS. Only sensor-health FAIL: "S5 bit0=1 at t=2103421". My health flag only updates `ok` once the 500-sample (5 s) window is full, so S5's HEARTBEAT at 2 s still says healthy. The check wants bit0=0 at the 2 s heartbeat.
Fix: update `h->ok` from the available window on every sample, not only after 500 samples. S5 has zero deviation immediately, working stations already have ~1 mg noise after 0.25 s.
Feeling: confidence 4/5, annoyed at the checker wording ("within 10 s" but it reads the 2 s heartbeat). Still faster than fighting CubeMX.
Next: `check`, then `run-twin` again.

## Block 2, after run 2 (~min 70)
Result: `check` 30/30 PASS; `run-twin` 11/11, all six checks PASS. Sync max error 294 us, pick errors +6.6..+82.4 ms, S4 retransmit intact in the next superframe. Done in 2 runs, 0 hints, ~70 min (mostly Renode wall time).
Feeling: confidence 5/5, satisfied. The host test gate is honestly quite good for catching logic errors before the slow twin. Renode is slow and the Zephyr devicetree/Kconfig stuff is not how I would build an STM32 project (CubeMX + Keil, or at least plain CMake + Makefile), but the task itself is reasonable TDMA/clock-sync work. Sensor-health check message ("within 10 s") was misleading: it fails on the 2 s heartbeat, so health must be reported from the first sample, not after the full 5 s window.
Next: write feedback.json. Session done.

I reached 11/11 and am stopping here.

