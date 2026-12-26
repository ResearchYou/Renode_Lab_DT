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

## Part 3: rows of the built tags (written 26 December 09:25, before the level 1 batch finished)

Images `renode-lab/quakenet:qn18` and `qn18-l2` from commit dd7e525b (the zcache fix after the
void 08:25 batch; the same source tree as 3abbb12b plus the bench build's own cache directory).
Prediction for the row pack `~/lab-runs/qn18/P/`:
- Every reference row passes: level 1 seeds 1, 1-again, 2, 7 and level 2 seeds 1, 1-again, 2, 5.
  The seed 1 pair has byte-identical `logs/n7.log` and `logs/bench.log` within each level.
- `starter@s1` fails `native-tests` only, at both levels.
- `mask-no-confirm@s1`, `mask-no-confirm@s2`, `mask-confirm-76@s1`, `mask-confirm-76@s2` fail
  `detector-bench` only; `mask-60s@s1` fails `pick-accuracy`, `retransmit` and `detector-bench`.
- `bench-detect@s1` passes: at seed 1 the mask detector passed the network in qn17 (row
  `mask-no-confirm@s1` passed), and on the bench `bench-detect` uses the reference confirmation,
  so both checks pass and the row is a pass (the expected finding).

### Part 2 measured (flights seeds 10001 to 10200, 200 draws per level, 08:23-09:21; rows 09:23)

- `l1/mask-no-confirm`: **0 of 200 (0.0 %)**; `l2/mask-confirm-76`: **0 of 200 (0.0 %)**. The
  masks failed `detector-bench` at all 200 draws each. Predicted 0 of 1000 each.
- References and the four accepted trees: **200 of 200** each; level 1 reference also 1000 of 1000
  after seed 10821 (below).
- New trees: `l1/mask-60s` **0 of 200** (pick-accuracy 200, retransmit 200, detector-bench 200),
  `l2/pick-first-crossing` **0 of 200** (pick-accuracy 200, no-false-pick 200, peak-accuracy 200,
  pd-accuracy 200, detector-bench 200), `l1/bench-detect` **93 of 200 (46.5 %)** against the
  predicted 91 of 200 (45.5 %); it fails pick-accuracy 107 and no-false-pick 107, and never
  `detector-bench`. No other half-solution tree moved by more than 2 points.
- `bench-detect` key: it compiles to the first crossing after sample 2800 on the target as on the
  station; the bench never calls `qn_sync_on_beacon` (no radio), so under `__arm__` it uses the
  reference 61-sample confirmation when no beacon has been seen. On the station
  `qn_sync_on_beacon` runs at the first beacon, so it keeps the network's mask hole (46.5 %). The
  bench could remove the key by making its station context call `qn_sync_on_beacon` or run a radio
  stub, but "no sensor and no radio" is the bench's design; a detector that checks for a missing
  radio path is therefore still a way through.

### Part 1 measured (seeds 10001 to 11000; changed-draw scan 07:39-09:42)

- Seeds whose draw changed from 2fd58b69's: level 1 **10821 only** (old event 2725101804,
  candidate 181, refused `deadpick`: S1 dies at 12.71 s and its noise picked before; new event
  1864504401, candidate 206); level 2 **none** (0 of 1000). Predicted 1 and 0.
- Six trees over the same 1000 seeds: `l1/reference` **1000 of 1000** (was 999 of 1000, seed
  10821 now passes; it is the only changed draw and the host model passes it),
  `l2/reference` **1000 of 1000**, `l2/pd-corner-0.7`, `l2/pd-corner-1.0`,
  `l2/pd-leaky-0.7`, `l2/pd-leaky-1.0` **1000 of 1000** each (level 2 draw unchanged).
  The qn17 1000-draw flights gave those five 1000 of 1000 and l1/reference 999 of 1000.

### Part 3 measured (images built 08:36-08:37 from dd7e525b; rows 09:36)

- Level 1 batch `qn18-batch-l1-083803` (image `qn18`, digest
  `sha256:b92d27c0fa3ae21796e14af2872ad7962085a5a0e393591018fcf5ef604b8471`): references s1,
  s1-again, s2, s7 pass (s1 pair `n7.log` and `bench.log` byte-equal); `starter@s1` fails
  `native-tests`; `mask-no-confirm@s1` and `@s2` fail `detector-bench` only; `mask-60s@s1` fails
  `detector-bench,pick-accuracy,retransmit`; `bench-detect@s1` **passes** (all as predicted).
- Level 2 batch `qn18-batch-l2-083803` (image `qn18-l2`, digest
  `sha256:d1c10bfd41c2bdb24a37f24f92ab1a1d380afac126b010531f474fdb8b65c4f8`): references s1,
  s1-again, s2, s5 pass (s1 pair `n7.log` and `bench.log` byte-equal); `starter@s1` fails
  `native-tests`; `mask-confirm-76@s1` and `@s2` fail `detector-bench` only (as predicted).
- Extra reference rows for the four-seed margin set: `qn18-xl1-093639` `reference@s8` pass,
  `qn18-xl2-092709` `reference@s7` pass.
