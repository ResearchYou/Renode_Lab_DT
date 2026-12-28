# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed problem.md for examples/checks. Looks like an online judge with 5 TODOs.
Starter files are tiny. The problem says do TODO 1 (sensor loop) and TODO 5 (health RMS) first because they are shortest.
Doing: accel_isr drains FIFO while COUNT>0, pops Z, timestamps with 10ms grid; health keeps 500-sample sum/sum2 and deviation RMS.
Expect: health host test passes; no way to test ISR natively so will run check.
Feeling: confidence 3/5, energy 2/5 (tired). C syntax is weird but loops are like Python.
Next: run `check`.
Result: health tests now pass (flat line tests gone from FAIL list). 13 failures left: detector, sync, retransmit. Compiler was happy, that's a relief.
Feeling: confidence 3/5, frustration 1/5. The TODO list is basically a checklist, like Codeforces subtasks.
Next: block 2 do sync or detector. Probably detector since 3 test groups depend on it... actually sync + retx are short. Read hint? not yet.
BLOCK DONE

## Block 2 (~min 31)
Doing: TODO 2 sync. Read the struct comment: net = local + offset, drift stored as slope*1e9. I'll store net-local for last 8 beacons and do least squares (like fitting a line, easy Python muscle memory). Then net_now uses offset + slope*(local-anchor) so holdover works.
Expect: sync tests pass (the 400 ppm / 8 s gap one too).
Feeling: confidence 3/5, tired. Lines are just doubles and loops.
Next: run check.
Result: sync tests pass! Down to 11 failures (detector 7, retransmit 4). Only 24 typed lines.
Feeling: confidence 4/5. This is like solving easy subtasks one by one.
Next: block 3 do qn_retx_on_ack/on_sent, they look tiny.
BLOCK DONE

## Block 3 (~min 55)
Doing: retransmission TODO. Read test for exact rules: beacon of sf only applies if sf > pending_sf; ack bit 1 clears; bit 0 sets send_now and retries++ up to 3, then clear.
Expect: 4 retransmit failures gone.
Result: all 4 retransmit tests pass, 6 failures left, all detector. 20 typed lines.
Feeling: confidence 4/5, on a roll. Detector is the last one and the bench check weights it 3, want it right.
Next: implement qn_detector_step carefully with 51-sample confirmation.
BLOCK DONE

## Block 4 (~min 75)
Doing: detector. Energy = z*z, circular sta_energy[50], lta_energy[1000], running sums. Ratio only if n>=1000 and lta>1e-4. On armed: first ratio>=4 sets pending/pending_n; must stay >=4 for 50 more (n-1-pending_n>=50), else clear pending. Confirm sets pick_n=pending_n-25, pick_valid, triggered, armed=false. Rearm when ratio<1.5.
Expect: all host tests pass. The boundary test checks 50 refused, 51 confirmed.
Feeling: confidence 3/5. Off-by-one is the risky part; the test example makes it clear.
Next: run check, then first network run.
Result: 43 checks, 0 failed, ALL PASS! Native suite green.
Feeling: confidence 5/5, pretty happy. Now only serve_slot in main.c is left before the real run.
Next: block 5 write serve_slot (TDMA slot, PICK/retransmit, HEARTBEAT every 10th sf), then run-twin.
BLOCK DONE

## Block 5 (~min 109)
Doing: serve_slot. Sleep until sf*200000 + slot_start(sf) + 2100us, check we didn't miss slot, send queued PICK or retransmission (pick first), then if sf%10==0 heartbeat with net_now(), status bits and rms*1000. Two separate ifs so both can go.
Expect: build + native-tests pass, then network run starts. Maybe some checks green (heartbeat/sync/health), detector/timing maybe issues.
Feeling: confidence 3/5, nervous about the twin; hardware stuff is not my thing.
Next: run-twin.
Result: FIRST TRY PASS! 21/21 points, all 12 checks green (audit not run). HEARTBEAT max error 343 us, all PICKs within 100 ms, S4 retransmitted, dead sensor S1 detected. Only the audit stage is not run in normal mode.
Feeling: confidence 5/5, surprised it went through on the first submit. Cool sim tho, way better than a Codeforces verdict.
Next: done.
BLOCK DONE