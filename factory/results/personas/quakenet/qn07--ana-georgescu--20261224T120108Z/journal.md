# Journal of Ana Georgescu

## Block 1, start (~min 2)
Read problem.md once, then quakenet.h, main.c, quakenet.c and the host tests. Straightforward
station firmware: FIFO ISR, 8-beacon clock regression, STA/LTA, variance health, TDMA slot
with ACK-driven retransmit. The structs and glue are already there, so I know exactly where
each piece goes.
Notes for other mentors:
- The spec/telemetry behaves like a classroom twin, not real hardware: the hub does not pace
  bytes by air time, so PICK+HEARTBEAT (28 ms of "air") both arrive in one 20 ms slot. The
  problem statement admits this; on a real 9600-baud radio the second frame would collide.
- `sleep_until()` and `ctrl_thread` use `netclock.offset_us` only, without the fitted drift.
  Beacons every 200 ms keep that tiny (tens of us), but during the 1 s F5 gap a 200+ ppm
  station is ~200 us off; still inside the 2 ms slot guard, and I use the full model
  (qn_sync_net_now) for the HEARTBEAT timestamp itself.
- `qn_retx.pending_sf` is uint8_t; superframe wraps at 256 (51.2 s). The 45 s run just
  fits, but any longer run would compare wrong across the wrap.

Implemented TODOs 1, 2, 3, 5, 6 in one pass (~150 lines, slightly over pace). ISR reads X,Y,Z
in that order (Z pops), timestamps from sample_index on the 10 ms grid, drops when the ring is
full. Sync: least-squares on (local, net-local) over the last 8 beacons, offset anchored at
latest beacon and drift kept for holdover. Detector: 51 consecutive samples >= 4.0, pick at
first crossing minus 25 samples, re-arm below 1.5. Health: variance over 500 samples.
Retx: PICK tracked pending until ACK bit, max 3 retries with same seq.
Expect: native tests all green. Running `check` now.
Result: 30 checks, 0 failed, ALL PASS on the first try. Now one twin run to see the whole
network (beacon timing, F4 retransmit, F5 holdover, S3 truck).
Feeling: confidence 4/5, frustration 1/5. The spec is unusually complete.
Next: `run-twin`.
Result: all 6 checks PASS, 11/11 points on the first twin run. heartbeat 22 per station,
sync p95/max 281 us, picks S1 +70.0 ms, S2 +26.6 ms, S3 +6.6 ms, S4 +25.0 ms, S6 +82.4 ms,
6 picks with no false ones, S5 flat, F4 retransmit intact in the next superframe.
Feeling: confidence 5/5, frustration 1/5. Solved in ~15 min of my time plus one run.

Mentor notes (realism / what students will struggle with):
- The twin's radio ignores air time when delivering bytes, so the spec's instruction to send
  PICK and HEARTBEAT back-to-back in one 20 ms slot works even though 28 ms of air is charged.
  Real hardware would need the heartbeat moved or a shorter slot; students will find the
  problem statement's own rule counter-intuitive.
- Sync accuracy was identical p95 and max (281 us) across all stations; likely one station
  (S2 or a late boot) dominates the tail. The 8-beacon LS fit and drift holdover are well
  within the 2 ms / 3 ms gates, so there is little pressure to get the regression exactly
  right; a simple last-beacon offset would almost pass except for S2 holdover.
- S6's pick at +82.4 ms is close to the +-100 ms limit; the confirmation rule (51 samples
  at ratio >= 4.0) and group-delay subtraction are the two places a student can easily lose
  this: using the confirmation sample instead of pending_n - 25, or triggering on the first
  crossing, both blow the budget.
- Detector: the given 51-consecutive-sample rule is very specific; a student implementing
  plain STA/LTA "trigger at 4.0" will get false triggers on the S3 truck and noise.
- Health: using raw RMS instead of deviation RMS is the obvious trap (S5 would look healthy).
  The 5 s window means S5 only reports unhealthy from ~5 s, inside the 10 s check.
- `sleep_until()` uses offset_us without drift; fine here (200 ms between beacons), but
  during F5 a fast crystal is ~200 us off. Mention this to students who ask about holdover.
- Retx struct pending_sf is uint8_t; superframe wraps at 256 = 51.2 s, just after this run.
- `d->pending` crossing needs n >= 1000 before comparing; below that lta_sum is tiny but
  the ratio can look large.

BLOCK DONE