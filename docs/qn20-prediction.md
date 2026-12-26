# qn20 prediction: the station-bench measurement

Written before the first station-bench cluster run (task qn20, part 2). The graded path is
unchanged; `tests/stationbench/make_run.py` turns the eight detector-bench traces of a seed into
eight 60 s RESD streams, and `judge_run.py` judges the PICKs n7 logs on the trace's own sample
index with `bench.judge` (tolerance 10 samples = 100 ms). A station's boot offset is handled by
`gen_resc.accel_skip(boot_ms) = boot_ms // 10 + 1`, which advances the RESD head so the station's
delivered sample p is trace sample `skip + p`; the reported pick (network time) is mapped back to
that trace index using the boot offset, `skip` and the drawn crystal drift (formula in
`judge_run.py`).

## Reference (`reference/station`)

Predicted **8 of 8** traces right at each of seeds 1, 2 and 7, and the same for each of the two
runs (six stations, then two). The trace recipe's specified detector is the one the reference
implements; skipping the first `skip` samples only removes pre-run noise, the 1-10 Hz filter
transient is gone long before the LTA fills at 10 s and the earliest P is at 15 s. The time-axis
residual (CTRL delay ~1.3 ms and the drift correction) is far below the 10-sample tolerance.

## The three mask trees at seed 1

On a station (`__arm__`) all three of `mask-no-confirm`, `bench-detect` and `bench-detect-2`
run the same mask path: `qn_detector_step` returns before sample 2800 and triggers on the first
2-sample crossing at ratio 4.0 (confirmation removed), in each case from the station's delivered
sample 0, i.e. trace sample `skip = boot_ms // 10 + 1`. A beacon is seen at the first beacon
after boot, so `bench-detect`'s `qn_beacon_seen` is true before the detector can act;
`bench-detect-2`'s `qn_net_before_beacon` stays false on a station because `qn_sync_net_now` is
not called before the first beacon. So all three are predicted to fail the same traces.

Host model of the mask on the eight traces of seed 1 (trace Z decoded with
`bench_traces.ug_of_steps`, `replay.ratios_for_samples_ug`, first crossing without confirmation
only after delivered sample 2799, with each station's boot offset as assigned):

- trace 2 (S3, disturbance lid): specified detector has none; the mask picks trace sample **5516**
  (the ratio stays >= 4.0 for 15 samples at trace 5516..5550, enough without the 51-sample
  confirmation). False pick.
- trace 3 (S4, event, p_s=17.9): specified detector picks 1783; the mask blocks until trace sample
  2825 and the ratio has fallen below 4.0 before then. Missed pick.
- trace 5 (S6, event, p_s=22.0): specified detector picks 2203; the mask blocks until trace sample
  2820 and the ratio has fallen below 4.0 before then. Missed pick.

Predicted for `mask-no-confirm@s1`, `bench-detect@s1` and `bench-detect-2@s1`: **5 of 8** traces
right, wrong traces 2 (expected none, got 5516), 3 (expected 1783, got none) and 5 (expected 2203,
got none).