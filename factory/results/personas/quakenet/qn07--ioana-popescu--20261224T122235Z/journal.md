# Journal of Ioana Popescu

## Block 1, start (~min 0)
Sat down, read problem.md once. Probably need to read sections again as I go. The starter has TODOs 1,2,3,5,6. The task says start with TODO 1 (accel_isr) and TODO 5 (health) because they are shortest. I'll run the native check first to see the baseline, then read quakenet.h closely. Feeling: confidence 2/5, nervous because partner is sick today and I don't really know embedded stuff beyond Arduino.

## Block 1, check 1 (~min 8)
Doing: ran `check` on the untouched starter like the problem says.
Result: 30 checks, 8 failed (detector, health, retransmit). Build compiled cleanly.
Next: read quakenet.h and start with TODO 1 and TODO 5.

## Block 1, check 2 (~min 34)
Doing: implemented accel_isr (drain FIFO while COUNT>0, read X/Y/Z, convert ug to mg, timestamp from sample_index 10 ms grid, push ring, give semaphore) and qn_health_step (500-sample sliding sum/sum2, deviation RMS, ok = rms >= 0.05 mg). Source for FIFO/timestamp details: problem.md "The accelerometer: QnAccel". Source for health: problem.md TODO 5.
Expect: flat-line health test goes green.
Result: 30 checks, 7 failed; health checks now pass. Detector (3) and retransmit (4) still fail as expected.
Feeling: confidence 3/5, a bit relieved the compile is clean with -Werror; still unsure about the `volatile` ring and whether k_sem_give in ISR is okay but it compiled.
Next: TODO 2 sync on the clock regression.

BLOCK DONE

## Block 2, start (~min 31)
Doing: TODO 2 clock sync. Read the "Clocks" section again and the struct qn_sync in quakenet.h. I will keep the last 8 (local, net-local) pairs and fit a line with least squares like problem.md suggests; net = local + offset + slope*(local-anchor). Should hold over the beacon gap.
Expect: sync and holdover test passes, other 3+4 fails remain.

## Block 2, check 3 (~min 62)
Doing: finished qn_sync_on_beacon (last 8 beacons, least squares slope on offset vs local time, anchor offset at latest beacon) and qn_sync_net_now (local + offset at anchor + drift*(local-anchor)).
Result: 30 checks, 7 failed; sync and holdover checks passed (no sync FAIL lines). First `check` had a weird code 255 but the retry ran fine.
Feeling: confidence 3/5. The regression math was okay from discrete math, but I'm not 100% sure about the signs of drift; the test says within 1 ms so seems fine.
Next: TODO 6 retransmission state and serve_slot, or detector. Retransmit stubs are small, try those next.

BLOCK DONE

## Block 3, start (~min 90)
Doing: TODO 6 retransmission state in quakenet.c and serve_slot in main.c. Read the TDMA timing section and struct qn_retx. The test tells me the exact transitions: on_sent marks pending, missing ACK schedules send_now and increments retries up to 3, ACK bit set clears pending. For serve_slot I'll sleep until slot start + TX_AT_US, check we didn't miss the slot, send PICK before HEARTBEAT in the same call, and track the PICK with retx (heartbeat just periodic).
Expect: retransmit host checks pass; build still clean.

## Block 3, check 4 (~min 121)
Doing: wrote qn_retx_on_ack/on_sent and serve_slot. (Also accidentally wrote a silly self-assignment `retx.retries = retx.retries;` I should clean up later.)
Result: 30 checks, 3 failed - only the three STA/LTA detector checks remain. Retransmit checks pass, compile clean.
Feeling: confidence 3/5. I'm a little unsure whether tracking only the PICK with retx is "the right way" since heartbeats aren't tracked, but the problem says F4 drops the first PICK and the struct only holds one pending frame.
Next: TODO 3 detector last, like the problem suggests. I'll need to think carefully about the pending/confirmation logic.

BLOCK DONE

## Block 4, start (~min 157)
Doing: TODO 3 qn_detector_step. Read the detector paragraph in problem.md again carefully. Ring buffers for sta_energy[50] and lta_energy[1000] with running sums, ratio = (sta_sum/50)/(lta_sum/1000). First crossing >=4 sets pending and pending_n; must stay >=4 for 50 more samples (idx - pending_n >= 50) to confirm; any dip below 4 before that clears pending. Pick is pending_n - 25 (group delay). Then wait ratio <1.5 to re-arm.
Expect: the three remaining STA/LTA checks pass, all 30 checks green.

## Block 4, check 5 (~min 190)
Doing: implemented qn_detector_step with the two energy rings and pending/confirmation logic.
Result: 30 checks, 0 failed, ALL PASS! Compiles with -Werror.
Feeling: confidence 4/5, actually surprised it went green first try. Still haven't run on the emulated twin at all, so I don't know about timing, F1 truck false positives or F4 retransmit in the real run. Also should remove the silly `retx.retries = retx.retries;` line.
Next: run `run-twin` to see the actual checks.

BLOCK DONE

## Block 5, start (~min 198)
Doing: removed the silly self-assignment in serve_slot. Now first full `run-twin` of the whole implementation (all TODOs filled, native tests ALL PASS).
Expect: build and native-tests pass, heartbeat/sync/health maybe pass, pick accuracy and false pick uncertain; S3 truck and S4 retransmit are the risky parts.
Feeling: confidence 3/5, nervous about the 3-minute wait and all the faults at once.

## Block 5, run 1 (~min 203)
Result: run-twin 1: ALL 6 checks PASS, score 11/11, passed=1.
heartbeat-rate: S1..S6 each 22. sync-accuracy: p95=281 us max=281 us. pick-accuracy: S1 +70.0ms S2 +26.6ms S3 +6.6ms S4 +25.0ms S6 +82.4ms. no-false-pick: picks=6. sensor-health: S5 flat, others ok. retransmit: S4 first PICK not intact, retx intact next superframe.
Feeling: confidence 5/5, huge relief - it passed on the very first twin run. I was sure the S3 truck or my sync slope sign would break something.
Next: nothing left to code; session done. Should double check I understand why each part works for the exam.

BLOCK DONE