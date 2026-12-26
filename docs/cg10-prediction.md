# cg10: prediction of the eighteen cluster rows

Written before the first row of the cg10 batches, from the cg09 rows and the check table.  The
images are `renode-lab/coldgate:cg10-l1` (`LAB_LEVEL=1`) and `renode-lab/coldgate:cg10-l2`
(`LAB_LEVEL=2`), built with `--revision` from the commit of this prediction.  Rows are run with
`--cpu 2 --mem 3Gi --full-output`, packs under `~/lab-runs/cg10/packs/cg10`, output under
`~/lab-runs/cg10/`.

Changes since cg09 that could move a row: the level 1 starter `firmware/src/gateway.c` is the
new 61-line single-client starter (blocking `zsock_accept` and `zsock_recv`, 0x0B from a 9-byte
array in place, `transact` and `answer_exception` stubs, no poll, no client array or header
helpers); the stub `rtu_rx.h` includes are reordered; both statements are rewritten and the
hints and instructor note follow the starter.  The reference, accepted trees, mutants, checks,
limits, draws and EXPECTED did not change: all 1000-seed twin numbers and expected verdicts
reuse cg09.

## Renode wall seconds

- Level 1 (32 virtual s, five machines): predicted **65 to 100 s** per row; the cg09 rows
  measured 64.7 to 87.7 s for the reference, accepted and silent rows.
- Level 2 (60 virtual s, five machines): predicted **120 to 160 s** per row; the cg09 rows
  measured 116.4 to 169.1 s for the reference, accepted and silent rows.  Nothing in the level
  2 image changed except the statement and the level 1 starter's stub `rtu_rx.h` include order.

## Rows (predicted exit code, verdict and failing checks)

Level 1 image `cg10-l1` (twelve graded checks: build, native-tests, trusted-inputs, run-completes
and the eight level 1 run checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level1 (poll_200) | 1 | 0 | pass | none |
| reference@s2 | reference/level1 | 2 | 0 | pass | none |
| reference@s3 | reference/level1 | 3 | 0 | pass | none |
| reference@s1-again | reference/level1 | 1 | 0 | pass | none |
| threads_450@s1 | accepted/threads_450 | 1 | 0 | pass | none |
| starter@s1 | firmware (61-line one-client starter, stubs) | 1 | 1 | fail | native-tests (the red host suite ends the run; build and trusted-inputs pass, the other checks not run) |
| starter@s2 | firmware | 2 | 1 | fail | native-tests (same) |
| starter@s3 | firmware | 3 | 1 | fail | native-tests (same) |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer (run-completes passes) |

Level 2 image `cg10-l2` (fifteen run checks plus build, native-tests and trusted-inputs):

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

## Predictions from the twin and the pairs

- The level 1 reference (poll_200) and threads_450 pass all level 1 checks at 200 of 200 twin
  seeds (cg08); the level 2 reference and five accepted level 2 trees pass 1000 of 1000 each
  (cg09, reused; the reference did not change).
- The new level 1 starter keeps the stub `mbap.c` and `rtu.c`, so its host suite count stays
  11 of 78 and the red host suite ends the run before Renode, giving the baseline `[build,
  trusted-inputs]` at seeds 1 to 3.  In the host twin it runs to the end at level 1 and level 2
  seeds 1 to 3 and passes none of the eight or fifteen run checks: the second client's socket
  is never accepted while the first is open (`two-clients`), a split request is read in pieces
  as several requests (`mbap`), nothing reaches the bus (`rtu-request`, `bus-timing`, `replies`,
  `no-answer`), immediate 0x0B misses the device PDU (`own-answer`) and a truncated read holds
  up the client (`broken-reply`).
- The level 2 starter is still the level 1 reference with TODO comments and passes 78 of 78
  host cases, failing `queue`, `broadcast` and `bad-requests` at seeds 1 to 3.
- The two reference seed 1 runs at each level are predicted to leave `scada.log`, `panel.log`,
  `fridge.log`, `rack.log`, `frames.txt` and `gw.log` `cmp`-equal (same image, same seed, serial
  execution).
- `docs/cg10-prediction.md` is committed alone; the next commit is the build from that commit,
  and the two `lab batch` pods follow (one per level, both at once).