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
