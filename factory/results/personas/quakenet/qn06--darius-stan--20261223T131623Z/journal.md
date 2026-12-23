# Journal — Darius Stan

## Block 1 (~min 5)
Skimmed problem.md mostly looking at the checks and examples. This is C firmware, first time. I see TODO 1 (sensor ISR) and TODO 5 (health) look shortest, did those first. Wrote the ISR to drain the FIFO in a loop and push samples to the ring (source: problem.md "The accelerometer: QnAccel"). Wrote health as sliding window deviation RMS and ok=false if below 0.05 mg (source: problem.md "Health"). Not sure about pointers/types but compiler will tell me.
Expect: health test maybe passes, detector/sync still fail.
Result: ran `check` (free). 30 checks, 7 failed: detector still fails, retransmit still fails. Health checks passed! Sync checks pass too even though I didn't touch sync? Weird, maybe tolerance.
Feeling: confidence 3/5, frustration 1/5. At least health green, but C is still strange.
## Block 2 (~min 95)
Doing: wrote network-clock sync as least-squares over last 8 beacons with drift/holdover (source: problem.md "Clocks" and hint topics list), and retransmission ACK logic (source: problem.md "TDMA timing" retransmission rule).
Result: ran `check`. 30 checks, 3 failed — only the detector tests left. Retransmission and sync checks pass.
Feeling: confidence 3/5, frustration 2/5. The math was okay because of Codeforces, but double/int64 and pointer stuff is sketchy.
## Block 3 (~min 145)
Doing: implemented STA/LTA detector with 50/1000 sample energy windows, ratio>=4, need 10 consecutive samples to confirm (learned the confirmation idea from hint topics list "confirmation"), pick = trigger - 25 samples, re-arm below 1.5.
Result: ran `check`: 30 checks, 0 failed, ALL PASS!
Feeling: confidence 4/5, frustration 1/5. Nice, the judge says accepted. Still need serve_slot in main.c though.
## Block 4 (~min 200)
Doing: wrote serve_slot in main.c with network-time slot wait, PICK/retransmit/heartbeat, status bits and noise RMS. First twin run got 4/11: sync and retransmit PASS, but S1 had a false early pick, S5 bit0 was 1 at first heartbeat, and some heartbeats were skipped.
Fix: tightened detector confirmation to 50 samples (0.5s) to reject brief noise; health ok no longer waits for full window; changed TX_AT to slot lead (2000us) and relaxed the post-wake missed-slot check.
Expect: heartbeats no longer dropped, S5 reports unhealthy immediately, no false S1 pick.
Result: ran `check` — 30 checks, 0 failed. Tried `run-twin` again but typing 70 changed lines this block used up all remaining session time (70 min over 69 left), so no run-time left to test the fixes. Frustrating — had fixes in but couldn't submit again.
Feeling: confidence 2/5, frustration 4/5. The judge gave 4/11 last run; fixes look right but weren't verified on the twin.
Next: would re-run twin to confirm heartbeat-rate, sensor-health, pick-accuracy and no-false-pick.
BLOCK DONE