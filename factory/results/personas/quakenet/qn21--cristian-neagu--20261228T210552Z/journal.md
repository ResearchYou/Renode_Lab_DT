# Journal of Cristian Neagu

## Block 1 (~min 38)
Did: hacked in the STA/LTA detector, 8-beacon clock regression and 5 s flat-line health right away; copied the rule from the problem for the detector.
Ran `check` twice: first 7 fails, clock holdover was off because I put the regression intercept in offset instead of the offset at the anchor. Fixed that. Now 43 checks, 5 failed — only the retransmission tests fail (stubs still).
Typing went over the 100-line allowance on the first pass, so I reverted the retx stubs to stay inside the block.
Feeling: confidence 3/5, annoyance 3/5 — the typing limit is a pain, I typed the whole detector before noticing.
Next: fill the two retx functions and accel_isr + serve_slot, then run the twin.
BLOCK DONE

## Block 2, run 1 (~min 45)
Did: filled the retx ACK/sent state, the accel FIFO drain ISR and serve_slot (PICK first, heartbeat on sf%10==0). `check`: 43 checks, 0 failed, ALL PASS.
Expect: build and native-tests green, first network run should show heartbeat/sync/health and maybe PICK issues.
Result run 1 (seed 2865887373): 14/21, 8 checks pass. PICKs ~2.5 s early, S2/S3 no PICK, noise RMS off, S2 no PICK so retx fail.
Tried run 2 after optimizing detector divisions and health sqrtf: 15/21, retx now passes, but PICKs still ~2.5 s early and RMS still off. Took hint 8.
Diagnosis: `sensor_thread` compares unbounded `ring_tail` to `ring_head` and indexes with `% 256`, so `ring_head` must be a monotonic counter too. I had wrapped `ring_head` to 0..255 and my full check compared wrapped head to unbounded tail; after 256 samples the thread spun on stale ring slots. Fixed ring_head to monotonic and full check `ring_head - ring_tail < SAMPLE_RING_LEN`.
Expect: normal sample stream now, PICK and RMS correct.
Result run 3 (seed 2247219207): PASS, 21/21! PICKs within 100 ms at all working stations, no false picks, health/RMS right, retx right. The ring counter wrap was the whole problem.
Feeling: relief 5/5, and the loop finally feels fast now that the network run stopped stalling on stale ring data.
BLOCK DONE

