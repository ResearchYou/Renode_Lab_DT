# Journal of Andrei Ionescu

## Block 1 (~min 10)
Read the starter files first (main.c, quakenet.c, header, tests) and skimmed problem.md after.
Not Zephyr-literate yet, but the stubs are plain C so this is straightforward. Implemented
accel FIFO drain (TODO 1), health deviation RMS (TODO 5) and the 8-beacon least-squares
clock sync with holdover (TODO 2) in one go. I'll leave the detector and TDMA/retx for the
next block to stay within the typing budget.
Feeling: confidence 4/5, frustration 1/5. Weird to have no shell/IDE, but the frame helpers
are clean.

## Block 1, check 1
Doing: running the native host tests after TODO 1/2/5.
Expect: sync, holdover and health checks pass; detector and retx still fail.
Result: exactly that — 30 checks, 7 failed, all in the detector and retransmission tests.
Sync and health are green on the first try.
Feeling: confidence 4/5, frustration 2/5. Annoyed the tests don't cover accel_isr.
Next: detector (TODO 3), retx and serve_slot (TODO 6).

## Block 2 (~min 45)
Wrote the STA/LTA detector with a 5-sample confirmation and pick = first crossing - 25
(group delay). Wrote retx tracking that only honours the ACK bit when the beacon's sf is
pending_sf+1, as the datasheet says ACK is for the previous superframe. Wrote serve_slot:
sleep to sf*200ms + slot + 2.5ms, verify airtime fits, PICK/retransmit has priority over
HEARTBEAT and a skipped heartbeat is caught up in the next slot.
Feeling: confidence 4/5, frustration 2/5. Wrote ~130 lines in one go like usual.
Next: check.

## Block 2, check 2 / run 1
Doing: native tests all green (30 checks, 0 failed). Now the full twin run with all five
TODO groups implemented.
Expect: heartbeat-rate, sync-accuracy, pick-accuracy, no-false-pick, sensor-health,
retransmit all pass first time; maybe timing jitter in serve_slot needs a tweak.
Result: 3/6 checks pass. Sync (281 us p95), health and retransmit pass. Failures:
- heartbeat-rate: gaps where a heartbeat was dropped by my post-wake time check — my TX
  target at slot+2.5 ms leaves only ~0.9 ms before a 14-byte frame would end past the
  slot tail, so jitter drops it. Drop TX_MARGIN to 0 (start right at slot+2 ms).
- S1 false PICK at 25.9 s, ratio hovered at 3.95 then crossed 4 for 5 samples. A 5-sample
  (50 ms) confirmation is too short for the brief noise; bump to 20 samples (200 ms).
  Pick time is still taken from the first crossing so timing should not shift.
Feeling: confidence 3/5, frustration 3/5. Annoying that everything was nearly right and
the tool gives only a truncated n7 log.
Next: fix and rerun.

## Block 2, run 2
Heartbeat rate fixed (22 per station) by moving TX to slot+2 ms. S1 still false-picked at
25.9 s even with 20-sample confirmation. Took hint 4 after two failed runs: wait until the
LTA window is full (d->n >= 1000), use fixed /50 and /1000 denominators, and require the
ratio to stay >= 4.0 for a full STA window (50 samples) before confirming. Changed that.
Expect: S1 starts comparing only after 10 s, the 26 s noise burst does not last 50 samples
so no PICK; real P at 37 s is sustained and confirmed; pick_n = pending_n - 25 keeps the
reported pick time unchanged.
Result: 5/6 pass! pick-accuracy S1 +70ms S2 +26.6 S3 +6.6 S4 +25 S6 +82.4, no-false-pick
pass, retx pass. Only heartbeat-rate fails: S1 gap 2,200,122 us (122 us over the 2.2 s
limit) because S1's queued PICK went out in the heartbeat superframe (FIFO burst made the
pick queue right after S1's sf slot), pushing the heartbeat one superframe late. Give
HEARTBEAT priority over a new PICK; keep retransmit priority over heartbeat so F4's next-
superframe rule holds.
Feeling: confidence 4/5, frustration 2/5. So close; 122 us is a silly margin.
Next: reorder serve_slot and rerun.

## Block 2, run 4
Result: 6/6 checks, 11/11 points, PASS. Heartbeats 22 each, p95 sync 281 us, picks within
83 ms, no false picks, S5 flat detected, S4 retransmission intact. Done in 4 twin runs
and 1 hint. Total time used about 95 minutes of 240.
Feeling: confidence 5/5, frustration 2/5. The tooling (no IDE, truncated logs, 4-9 min
wall per run) is the only annoying part; the HAL-free plain-C logic is fine.
BLOCK DONE