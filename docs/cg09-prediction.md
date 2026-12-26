# cg09: prediction of the eighteen cluster rows

Written before the first row of the cg09 batches, from the twin flights of cg08 and cg09 and
from the check table.  The images are `renode-lab/coldgate:cg09-l1` (`LAB_LEVEL=1`) and
`renode-lab/coldgate:cg09-l2` (`LAB_LEVEL=2`), built from commit `7be2a699` with `--revision`
(`docker/Dockerfile` unchanged since cg08).  Rows are run with `--cpu 2 --mem 3Gi --full-output`,
packs under `~/lab-runs/cg09/packs/cg09`, output under `~/lab-runs/cg09/`.

Changes since cg08 that could move a row: the level 2 reference (`reference/level2/src/gateway.c`)
now waits 150 ms after a broadcast (was 100 ms; `90b98bca`); the level 1 starter is the real
starter (one client, always 0x0B, stub `mbap.c`/`rtu.c`, sample host suite; `0541c5a9`); the
level 2 starter is the level 1 reference with TODO comments only, same code; the statements and
hints are documentation.

## Renode wall seconds

- Level 1 (32 virtual s, five machines): predicted **65 to 100 s** per row; the cg08 seed 1 to 3
  rows measured 71.5 to 74.0 s and silent 64.7 s.
- Level 2 (60 virtual s, five machines): predicted **120 to 160 s** per row; cg08 measured 130.5 s
  for reference (seeds 1 to 3), 120.4 s for seed 1 again, 100.1 s queue4 and 104.4 s silent.  The
  150 ms broadcast rest adds 0.1 virtual s only.

## Rows (predicted exit code, verdict and failing checks)

Level 1 image `cg09-l1` (twelve graded checks: build, native-tests, trusted-inputs, run-completes
and the eight level 1 run checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level1 (poll_200) | 1 | 0 | pass | none |
| reference@s2 | reference/level1 | 2 | 0 | pass | none |
| reference@s3 | reference/level1 | 3 | 0 | pass | none |
| reference@s1-again | reference/level1 | 1 | 0 | pass | none |
| threads_450@s1 | accepted/threads_450 | 1 | 0 | pass | none |
| starter@s1 | firmware (one client, 0x0B, stubs) | 1 | 1 | fail | native-tests (the red host suite ends the run; build and trusted-inputs pass, the other checks not run) |
| starter@s2 | firmware | 2 | 1 | fail | native-tests (same) |
| starter@s3 | firmware | 3 | 1 | fail | native-tests (same) |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer (run-completes passes) |

Level 2 image `cg09-l2` (fifteen run checks plus build, native-tests and trusted-inputs):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level2 (l2_poll, 150 ms rest) | 1 | 0 | pass | none |
| reference@s2 | reference/level2 | 2 | 0 | pass | none |
| reference@s3 | reference/level2 | 3 | 0 | pass | none |
| reference@s1-again | reference/level2 | 1 | 0 | pass | none |
| queue4@s1 | accepted/l2_queue4 | 1 | 0 | pass | none |
| starter@s1 | levels/2/firmware (level 1 reference) | 1 | 1 | fail | queue, broadcast, bad-requests |
| starter@s2 | levels/2/firmware | 2 | 1 | fail | queue, broadcast, bad-requests |
| starter@s3 | levels/2/firmware | 3 | 1 | fail | queue, broadcast, bad-requests |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer, late-reply, stalled-client, reconnect, queue, broadcast, bad-requests (run-completes passes) |

## Predictions from the twin, and the pairs

- Level 1 reference (poll_200) and threads_450 pass all level 1 checks at seeds 1 to 200 in the
  twin (cg08 item 0): 200/200 each.
- Level 2 reference (reference/level2 with the 150 ms broadcast rest) passes 1000/1000 twin seeds
  (`~/lab-scratch/cg09/twin_after.json`); the five accepted level 2 trees pass 1000/1000 each
  (`~/lab-scratch/cg09/acc/*/summary.json`), including l2_queue4.  The level 1 reference
  (levels/2/firmware) fails queue, broadcast and bad-requests on 200 of 200 level 2 seeds (cg06).
- The level 1 starter fails native-tests with its stub `mbap.c` and `rtu.c`; its exact case count
  is recorded in the row's detail and is predicted below 78 of 78 (the cg08 stand-in passed 10).
- The two reference seed 1 runs at each level are predicted to leave `scada.log`, `panel.log`,
  `fridge.log`, `rack.log` and `frames.txt` `cmp`-equal (same image, same seed, serial execution).
- `docs/cg09-prediction.md` is committed alone; the next commit starts the two `lab batch` pods
  (one per level).
