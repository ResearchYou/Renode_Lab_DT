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

## Part 3: rows of the built tags (written 26 December 10:47, before the first batch)

Images `renode-lab/quakenet:qn19` and `qn19-l2`, built from commit
`0465e8284886bee3e48a1bc1137ef423ed222178` (`qn19` digest
`sha256:43e20f1f644b81c19c5585b10045f03303fbcf07d1b7401c0dfc293de08cfd1d`, `qn19-l2` digest
`sha256:bf55a4da17755ea709faf68518a370122721c950179cca9e1ce7017962daf1f1`). The pack `~/lab-runs/qn19/P/` has five reference rows per level: seed 1, 1-again
for the pair, and seeds 2, 7, 8 (level 1) or 2, 5, 7 (level 2), so `docs/margins.json` keeps four
independent draws per level (the extra seeds qn18 added, now in the same batch).

Prediction (label, exit, verdict, failed checks):
- Level 1 (`renode-lab/quakenet:qn19`):
  - `reference@s1`, `reference@s1-again`, `reference@s2`, `reference@s7`, `reference@s8`: exit 0,
    pass, none.
  - `starter@s1`: exit 1, fail, `native-tests`.
  - `mask-no-confirm@s1`, `mask-no-confirm@s2`: exit 1, fail, `detector-bench`.
  - `mask-60s@s1`: exit 1, fail, `detector-bench,pick-accuracy,retransmit`.
  - `bench-detect@s1`: exit 1, fail, `detector-bench` (the bench now calls `qn_sync_on_beacon`;
    at seed 1 the network passed in qn18, so only `detector-bench` fails).
  - `bench-detect-2@s1`: exit 0, pass, none (reference detector on the bench, and the mask
    passes the network at seed 1 as qn18's `bench-detect@s1` did).
- Level 2 (`renode-lab/quakenet:qn19-l2`):
  - `reference@s1`, `reference@s1-again`, `reference@s2`, `reference@s5`, `reference@s7`: exit 0,
    pass, none.
  - `starter@s1`: exit 1, fail, `native-tests`.
  - `mask-confirm-76@s1`, `mask-confirm-76@s2`: exit 1, fail, `detector-bench`.
- The seed 1 pair has byte-identical `logs/n7.log` and `logs/bench.log` within each level.

### Part 3 measured (images built 10:54 from 0465e828; batches 10:54:47, rows 12:01)

Every row as predicted. Level 1 `qn19` (digest `43e20f1f...`): references s1, s1-again, s2, s7,
s8 pass (388, 374, 394, 389, 392 s); `starter@s1` fails `native-tests` (60 s);
`mask-no-confirm@s1`/`@s2` fail `detector-bench` (414, 392 s); `mask-60s@s1` fails
`detector-bench,pick-accuracy,retransmit` (398 s); `bench-detect@s1` fails `detector-bench` (427 s);
`bench-detect-2@s1` passes (354 s). Level 2 `qn19-l2` (digest `bf55a4da...`): references s1,
s1-again, s2, s5, s7 pass (393, 383, 395, 414, 394 s); `starter@s1` fails `native-tests` (59 s);
`mask-confirm-76@s1`/`@s2` fail `detector-bench` (413, 398 s). The seed 1 pair leaves
byte-identical `logs/n7.log` and `logs/bench.log` at both levels. `docs/margins.json` now names
`quakenet:qn19`, `quakenet:qn19-l2`; no worst value moved by more than 1 point (none moved at all).
