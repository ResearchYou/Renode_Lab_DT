# qn18 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## Part 1: seed 10821, the dead station before it dies (written 26 December 07:12, before any run)

Change: `judge_event` and `judge_event_l2` generate the dying station's stream up to `dead_from`
instead of 0 s, which uses the main random generator the same way (the sample noise uses its own
generator from one 64-bit draw), and refuse an event whose specified detector (51-sample
confirmation at level 1, 140 at level 2) picks that station before it dies. Only candidates whose
dying station's noise (or level 2 S3's truck) held the ratio long enough change.

Prediction:
- Seeds 10001 to 11000 whose draw differs from 2fd58b69's: level 1 **1** (95 % range 0 to 4, from
  the 1 failure of 1000 seen in qn17); level 2 **0** (the 140-sample confirmation holds far less
  often than 51).
- `l1/reference`, `l2/reference` and the four accepted trees over those 1000 seeds: **1000 of 1000**
  each after the change (`l1/reference` was 999 of 1000 before, seed 10821).

## Part 2: detector bench (written 26 December 07:33, before the spike and before any flight)

The bench: 8 traces of 60 s (100 Hz, 14-bit steps), from the run's seed after the build:
4 event + a disturbance of the level's kinds (truck/pump/lid at level 1, truck/knock at level 2;
disturbance ends 11 to 40 s before P and starts after the LTA fills, except the lid which ends
before 10 s as F10 does), 2 disturbance only, 2 event only; at least one event trace has its P
before 28 s (so a fixed sample mask misses it). A trace is accepted only when the specified
detector answers with the margins of draw_run.py (pick within 75 ms, one pick; level 2 P holds
187 samples and no pre-P run above 105; disturbances are not picked and a knock holds 97 or more).
Check: every pick within 100 ms of the model's, none where the model has none; fewer trace lines
than traces fails, not void.

Prediction:
- With the bench, `l1/mask-no-confirm`: **0 of 1000** (was 23 of 50 = 46 %); `l2/mask-confirm-76`:
  **0 of 1000** (was 50 of 50 = 100 %). A mask that still passes: waiting for a fixed sample T
  below the earliest P (T <= 14 s, i.e. shorter than the LTA itself) with the right confirmation
  is indistinguishable from a right detector and passes 1000 of 1000; so would a mask T above the
  latest P of every trace (T > end), which is what fails in the 45 s network run.
- Both references and the four accepted trees: **1000 of 1000** each.
- Other trees of tests/half_solutions whose share moves by more than 2 points: none besides the
  two masks. The new trees: `l1/mask-60s` 0 of 200, `l2/pick-first-crossing` 0 of 200.
  `l1/bench-detect` passes the bench (it keys on what the bench does not do, planned: no
  qn_sync_on_beacon / radio path) and keeps the network share of whatever it does there; if it
  passes draws, the bench can be told from the station and the key is reported.

### Part 2 addendum, before the flights (26 December 07:56)

`l1/bench-detect` behaves as `mask-no-confirm` on the station and as the reference detector on the
bench: predicted **91 of 200** (the 23 of 50 = 46 % the mask passed, 46 % of 200), i.e. it passes
the bench and keeps the network hole; the bench can only remove the key it uses by making the
station's radio path look present (or it keeps failing the bench and passes 0 of 200).
