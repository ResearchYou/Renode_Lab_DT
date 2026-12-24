# Journal of Darius Stan

## Block 1, check 1-2 (~min 25)
Skimmed problem.md mostly looking at the checks and examples. C firmware is weird; the starter has TODOs with comments saying what to write, so I mostly followed those. Filled accel_isr so it drains FIFO while COUNT > 0, converts Z from micro-g to mg, timestamp from sample_index (from problem.md "The accelerometer"). Also did health with sliding window sum and sum2, deviation RMS, ok if rms >= 0.05 (from problem.md "Health").
First `check`: health passed, detector and retransmission still fail. Second `check`: 30 checks, 7 failed (same ones). Compiler didn't complain, good.
Feeling: confidence 3/5, frustration 2/5. C is annoying but the comments basically give the code away. Too much text in the problem though.
Next: TODO 2 sync and maybe retransmission.
BLOCK DONE

## Block 2, check 3 (~min 80)
Did sync: store net-local offset per beacon in 8-slot window, least squares slope = drift, offset at anchor, then qn_sync_net_now adds offset + drift*dt (from problem.md TODO 2 and hint topic list; test_sync_and_holdover showed the 180 ppm case). Did retransmit tracking: ACK bit set clears pending; missing ACK increments retries and sets send_now until 3 max (from test_retransmit_on_missing_ack expectations, which spelled out the exact states).
Ran `check`: 30 checks, 3 failed — only detector left. Sync/holdover and retransmit tests now pass.
Feeling: confidence 4/5, frustration 2/5. Trial-and-error with the test messages actually worked fast. Writing regression in C with doubles was fine.
Next: detector STA/LTA, then serve_slot in main.c.
BLOCK DONE

## Block 3, check 4 (~min 130)
Wrote the STA/LTA detector. Squared band-passed Z, two ring buffers 50 and 1000 with running sums, ratio = (sta/50)/(lta/1000). Only compare after 1000 samples. Pending on ratio >= 4, confirm after 50 more samples all >= 4, pick_n = pending_n - 25, re-arm below 1.5 (all from problem.md TODO 3 and the test's comments). Messed up indexing at first in my head but translated to idx = d->n before increment so pick_n matches process_sample's math.
`check` => 30 checks, 0 failed, ALL PASS. Nice.
Feeling: confidence 5/5, frustration 1/5. Host tests all green. Now the scary part, the actual twin / hardware.
Next: serve_slot TODO 6 (sleep until slot, PICK then HEARTBEAT every 10th sf) and run-twin once.
BLOCK DONE

## Block 4, run 1 (~min 180)
Wrote serve_slot: sleep_until slot start + TX_AT_US, check we're before slot_end - tail, then if retx pending send PICK with retx.seq, else if pick_queued send new PICK and clear queued, then if sf % 10 == 0 build HEARTBEAT with qn_sync_net_now(now), status bits and rms ug. PICK before HEARTBEAT, two separate ifs (from problem.md "Slot priority").
First run-twin: 5/6 checks pass, score 9/11. S5 gets a false PICK at 12.01s, before real P arrival at 37.36s. S5 is the flat sensor, so its band-passed values are tiny floating-point garbage and the ratio goes crazy. Weird, ratio_at_trigger 2.66 in report. Health says S5 bit0=0 correctly.
Fix: in process_sample only accept trig_now if health.ok (hint said ignore flat-lined sensor). One line.
`check` still ALL PASS.
BLOCK DONE

## Block 4, run 2 (~min 210)
Ran run-twin again: 11/11 points, all 6 checks PASS! no-false-pick picks=6, sync max 295us, pick within 100ms, F4 retransmit intact. Done!
Feeling: confidence 5/5, frustration 1/5. The simulation is cool, and the tests basically walk you through the code. Still way too much text in problem.md; I only read the examples and TODO comments.