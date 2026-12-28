# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom, then the header and the TODO comments. It is a lot:
sensor FIFO, clock sync, STA/LTA, health, TDMA. The starter says to do TODO 1 and TODO 5 first.
I did TODO 1 in main.c: drain COUNT until 0, read X and Y before Z (because reading Z pops),
convert Z micro-g to mg by /1000, timestamp from accel_start_us + (idx+1)*10 ms, push in the
ring unless full, and give sample_sem every time. I nearly read Z before X/Y the first time,
then I remembered the comment "Reading Z pops". Feeling: confidence 2/5, a bit anxious.
Next: compile with check to see if I at least did not break the build.
Result: check still shows 17 failed, all in the quakenet.c stubs (detector, sync holdover,
health, retransmit). My main.c change is not compiled by check, so no error shown there.
Feeling: confidence 2/5, frustration 2/5. At least I understand the first TODO now.
Next block: TODO 5 health, it looks shortest.

## Block 2, check (~min 28)
Doing: TODO 5 health in quakenet.c. Kept a 500-sample window with sum and sum2, subtract the
old sample when full, compute variance as sum2/n - mean^2, rms = sqrt(var), ok = rms >= 0.05
(source: problem.md "Health" and "Deviation RMS vs raw RMS").
Expect: the health tests in check go green.
Result: check now 43 checks, 13 failed — all the health lines disappeared. Good.
Feeling: confidence 3/5, a bit relieved. The sqrt(var) with tiny negative var worried me so I
clamped var to 0; tests pass.
Next: TODO 2 sync, but the regression over 8 beacons looks like the hardest math part.

## Block 3, check (~min 60)
Doing: TODO 2 sync. Stored offset=net-local per beacon in the 8-entry ring, then least-squares
slope of offset against local time; drift stored as slope*1e9 (source: problem.md "Clocks" and
the struct comment in quakenet.h). qn_sync_net_now adds offset + drift*(local-anchor)/1e9.
Expect: the two holdover tests go green.
Result: check 43 checks, 11 failed — sync lines gone. Typed 34 lines, so this block is charged
27 minutes instead of 20; I should be more careful about line count.
Feeling: confidence 3/5, proud the regression worked first try. Writing double slope and
rounding to int64 felt a bit scary but tests allow 0.5 ms.
Next: TODO 6 retransmission (qn_retx_on_ack / on_sent), still in quakenet.c.

## Block 4, check (~min 75)
Doing: TODO 6 retransmission in quakenet.c. The test made the ACK timing clear: beacon sf
speaks about sf-1, so only act when sf == pending_sf + 1. On bit 0 increment retries and set
send_now while retries < 3, else clear pending. on_sent stores pending_sf/seq, clears send_now,
and a fresh send sets pending, retries=0.
Expect: the retransmit tests pass.
Result: check 43 checks, 6 failed — only detector tests left.
Feeling: confidence 3/5. Careful with "+1" but test passed.
Next: TODO 3 detector, the big one.

## Block 5, check (~min 105)
Doing: TODO 3 detector. Maintained ring energy for STA 50 and LTA 1000 with running sums,
compare ratio only after n>=1000 and lta_sum>1e-4. Pending at first ratio>=4.0, clear if ratio
drops below 4.0, confirm when idx-pending_n>=50 (first plus 50 more), pick_n=pending_n-25.
After pick disarmed until ratio<1.5. (source: problem.md TODO 3)
Expect: host tests all pass.
Result: 43 checks, 0 failed, ALL PASS! Very relieved. Typed 37 lines so block cost 29.6 min.
Feeling: confidence 4/5. The confirmation counting was the part I had to read twice, the
example (1500 then 1550) helped.
Next: TODO 6 serve_slot in main.c. Then the twin run.

## Block 6, ~min 141
Doing: TODO 6 serve_slot in main.c. sleep_until(slot_net + TX_AT_US), check we are not past
the 14-byte air-time deadline, then PICK (new pick_queued or retx.send_now with same seq),
then independent if for HEARTBEAT every 10th sf with net_now() prediction, status bits and
rms_mg*1000 ug. seq = sf/10 (source: problem.md "TDMA timing" and "Message types").
Also changed qn_retx_on_ack condition from sf == pending_sf+1 to sf <= pending_sf ignore, so
the pending PICK is acted on after the 8 s beacon gap ("act on the next beacon you receive").
Expect: build ok, heartbeat and sync likely pass, maybe retransmit; detector picks maybe false.
Typing: about 30 lines, block costs ~24 min. I am at minute ~141 now, no run this block.
Feeling: confidence 3/5, worried about the 2 ms heartbeat time and any false trigger.
Next block: run-twin.

## Block 7, run 1 (~min 140)
Doing: first full run-twin after filling all five TODOs.
Expect: build passes; sync, heartbeat, retransmit, health should mostly pass; I am nervous
about detector picks and false triggers from noise.
Result: fail, 14/21. Build, native tests, detector bench, heartbeats, sync, TDMA all PASS.
Pick fail: S1 pick 2.5 s early, S4 pick at 4.47 s, S5 pick 2.5 s early; S3 no PICK. Also
noise RMS mismatch at S3, S4, S5 around specific times (our RMS lags real samples by ~2.5 s).
Feeling: confused, then I looked at the numbers: 2.5 s is about the 256-sample ring!
I found it: starter's ring_tail grows without modulo (ring_tail++), but my ISR kept
ring_head modulo 256. So after 256 samples head wrapped and the full/empty comparison broke,
ring overflowed and old samples got processed late. Changed ring_head to be unbounded too,
index sample_ring[ring_head % SAMPLE_RING_LEN], and check ring_head - ring_tail < LEN.
Expect next run: picks and RMS should line up.
Typing this block only ~4 lines. Next block: run-twin again.

## Block 8, run 2 (~min 158)
Doing: run-twin after fixing the ring head overflow.
Expect: picks line up with P arrivals and noise RMS matches.

Result: PASS! 21/21 points, all 12 non-audit checks passed. Picks S1=-73ms S2=+11.6ms
S3=+33.6ms S4=-44.3ms S5=+71.7ms, dead sensor S6 flat, retransmissions correct (S3 not acked,
sent 4 times; S4 collided then repeated). Heartbeats max 342 us error even in beacon gap;
first byte 2320..3440 us into slot. The ring wrap fix was the whole problem.
Feeling: confidence 5/5, very relieved and honestly a bit proud. Next: write feedback.json
when the harness asks.

BLOCK DONE