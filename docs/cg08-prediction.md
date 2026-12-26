# cg08: prediction of the eighteen cluster rows

Written before the first row of the cg08 batches, from the twin flights of cg05, cg06 and cg07
and from the check table.  The images are `renode-lab/coldgate:cg08-l1` (`LAB_LEVEL=1`) and
`renode-lab/coldgate:cg08-l2` (`LAB_LEVEL=2`), built from this branch's head; rows run with
`--cpu 2 --mem 3Gi`, packs under `~/lab-runs/cg08/packs`, output under `~/lab-runs/cg08/`.

## Renode wall seconds

- Level 1 (32 virtual s, five machines): predicted **70 to 100 s** per row; cg05 accepted rows
  were 80 to 95 s by estimate.
- Level 2 (60 virtual s, five machines): predicted **120 to 160 s** per row; cg06's accepted
  l2_poll rows measured 114.1 to 123.9 s and cg07's rows 135.8 to 158.5 s on the same five
  machines.  The design's limit is 160 s.  If a reference row goes over 160 s it is reported
  and nothing is shortened.

## Rows (predicted exit code, verdict and failing checks)

Level 1 image `cg08-l1` (twelve graded checks: build, native-tests, trusted-inputs,
run-completes and the eight level 1 checks):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| l1-reference@s1 | reference/level1 (poll_200) | 1 | 0 | pass | none |
| l1-reference@s2 | reference/level1 (poll_200) | 2 | 0 | pass | none |
| l1-reference@s3 | reference/level1 (poll_200) | 3 | 0 | pass | none |
| l1-reference@s1-again | reference/level1 (poll_200) | 1 | 0 | pass | none |
| l1-threads@s1 | accepted/threads_450 | 1 | 0 | pass | none |
| l1-starter@s1 | stand-in starter (empty pure functions, always_0b gateway) | 1 | 1 | fail | native-tests (red host suite ends the run; build and trusted-inputs pass, the other checks not run) |
| l1-starter@s2 | stand-in starter | 2 | 1 | fail | native-tests (same) |
| l1-starter@s3 | stand-in starter | 3 | 1 | fail | native-tests (same) |
| l1-silent@s1 | silent gateway (sleeps; reference mbap.c and rtu.c) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer (run-completes passes) |

Level 2 image `cg08-l2` (fifteen run checks plus build, native-tests and trusted-inputs):

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| l2-reference@s1 | reference/level2 (l2_poll) | 1 | 0 | pass | none |
| l2-reference@s2 | reference/level2 (l2_poll) | 2 | 0 | pass | none |
| l2-reference@s3 | reference/level2 (l2_poll) | 3 | 0 | pass | none |
| l2-reference@s1-again | reference/level2 (l2_poll) | 1 | 0 | pass | none |
| l2-queue4@s1 | accepted/l2_queue4 | 1 | 0 | pass | none |
| l2-starter@s1 | stand-in starter (level 1 reference poll_200) | 1 | 1 | fail | queue, broadcast, bad-requests |
| l2-starter@s2 | stand-in starter | 2 | 1 | fail | queue, broadcast, bad-requests |
| l2-starter@s3 | stand-in starter | 3 | 1 | fail | queue, broadcast, bad-requests |
| l2-silent@s1 | silent gateway (sleeps; reference mbap.c and rtu.c) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer, late-reply, stalled-client, reconnect, queue, broadcast, bad-requests (run-completes passes) |

## Predictions from the twin, and the pairs

- Level 1 reference (poll_200) and threads_450 pass all level 1 checks at seeds 1 to 200 in the
  twin (item 0, after the R22 rule): 200/200 each.
- Level 2 reference (l2_poll) and l2_queue4 pass all fifteen checks at seeds 1 to 200 in the
  twin: 200/200 each.
- The stand-in starter at level 2 is poll_200: cg06 measured it failing queue, broadcast and
  bad-requests on 200 of 200 level 2 seeds, passing the other twelve checks.
- The two reference seed 1 runs at each level are predicted to leave `scada.log`, `panel.log`,
  `fridge.log`, `rack.log` and `frames.txt` `cmp`-equal (same image, same seed, serial execution).
- `docs/cg08-prediction.md` is committed alone; the next commit builds the images and starts the
  two `lab batch` pods (one per level).