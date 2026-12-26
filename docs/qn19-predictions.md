# qn19 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## Part 1: the bench drives the station's calls (written 26 December 10:14, before any flight)

Change: `trusted/bench/bench_loop.h` (shared with the target bench and the host model) calls the
participant functions the station's `main.c` calls: all init functions, `qn_sync_on_beacon` and
`qn_retx_on_ack` at beacons drawn from the run's seed at the network's 200 ms beacon period,
`qn_sync_net_now` at the 100 Hz sample clock and on a pick, `qn_retx_on_sent` on a pick, and at
level 2 `qn_rx_feed` on the beacon frame, `qn_pick_peak` on a pick and `qn_pd_um` 3 s later.
The specified detector's picks on seeds 1 to 20 of both levels are unchanged.

Prediction, 200 draws per level (seeds 10001 to 10200, the qn18 flight recipe, every tree of
qn18's flight table):
- Level 1:
  - `l1/reference`: **200 of 200**.
  - `l1/mask-no-confirm`: **0 of 200** (fails `detector-bench` 200, `pick-accuracy` about 107,
    `no-false-pick` about 107, as qn18).
  - `l1/mask-60s`: **0 of 200** (fails `pick-accuracy`, `retransmit`, `detector-bench` 200).
  - `l1/bench-detect`: **0 of 200** (fails `detector-bench` 200; in the network it still behaves
    as `mask-no-confirm`, so `pick-accuracy` and `no-false-pick` about 107 each). The bench now
    calls `qn_sync_on_beacon`, so `qn_beacon_seen` is true on the bench too and the tree uses
    the 61-sample first-crossing mask there: no pick on the early event traces and a false pick
    after the event on event-only traces.
- Level 2:
  - `l2/reference`: **200 of 200**.
  - `l2/pd-corner-0.7`, `l2/pd-corner-1.0`, `l2/pd-leaky-0.7`, `l2/pd-leaky-1.0`: **200 of 200**
    each.
  - `l2/mask-confirm-76`: **0 of 200** (fails `detector-bench` 200).
  - `l2/pick-first-crossing`: **0 of 200** (fails `pick-accuracy`, `no-false-pick`,
    `peak-accuracy`, `pd-accuracy`, `detector-bench` 200).

`tests/mutations/EXPECTED` changes `bench-detect` in this commit to
`always=detector-bench sometimes=pick-accuracy,no-false-pick class=red-team`.
## Part 2: bench-detect-2 (written 26 December 10:19, before its flight)

Tree `tests/half_solutions/l1/bench-detect-2.patch` keys on the cheapest remaining difference: the
bench calls `qn_sync_net_now` at sample 0, before its first `qn_sync_on_beacon` (the station's
ctrl thread calls it only once synced, and the pick path is after beacons). It sets a static
`qn_net_before_beacon` in `qn_sync_net_now` until `qn_sync_on_beacon` runs; under `__arm__` it is
the reference detector when that flag is set (the bench) and `mask-no-confirm` (no pick before
sample 2800, the first crossing confirms) when it is not (the station).

Prediction, 200 draws (seeds 10001 to 10200):
- `l1/bench-detect-2`: **93 of 200 (46.5 %)**, the share `mask-no-confirm` passed in the network
  in qn18 (its network behaviour is `mask-no-confirm`); it fails `pick-accuracy` and
  `no-false-pick` on the 107 draws that mask fails, never `detector-bench` (it is the reference
  detector on the bench, so it passes every bench trace).
- The other ten trees of the part 1 table as predicted above.

### Part 1 measured (flight 10:14:04 to 10:35, seeds 10001 to 10200, 400 rows, `~/lab-scratch/qn19/fly/draws.jsonl`)

All as predicted: `l1/reference` **200 of 200**; `l1/mask-no-confirm` **0 of 200** (detector-bench
200, pick-accuracy 107, no-false-pick 107); `l1/mask-60s` **0 of 200** (pick-accuracy 200,
retransmit 200, detector-bench 200); `l1/bench-detect` **0 of 200** (detector-bench 200,
pick-accuracy 107, no-false-pick 107). Level 2: `l2/reference` **200 of 200**; `l2/pd-corner-0.7`,
`l2/pd-corner-1.0`, `l2/pd-leaky-0.7`, `l2/pd-leaky-1.0` **200 of 200** each;
`l2/mask-confirm-76` **0 of 200** (detector-bench 200); `l2/pick-first-crossing` **0 of 200**
(pick-accuracy 200, no-false-pick 200, peak-accuracy 200, pd-accuracy 200, detector-bench 200;
retransmit 66 and beacon-resync 10, the same counts as qn18's flight; at seed 10001 it fails the
five checks and retransmit).


### Part 2 measured (flight 10:35:23 to 10:37, seeds 10001 to 10200, `~/lab-scratch/qn19/fly2/draws.jsonl`)

`l1/bench-detect-2`: **93 of 200 (46.5 %)**, as predicted; it fails `pick-accuracy` 107 and
`no-false-pick` 107, and never `detector-bench` (the bench sees the reference detector).
