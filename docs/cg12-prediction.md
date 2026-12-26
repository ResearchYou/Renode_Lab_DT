# cg12: prediction of the eight cluster rows

Written before the first row of the cg12 batches.  The images are
`renode-lab/coldgate:cg12-l1` (`LAB_LEVEL=1`) and `renode-lab/coldgate:cg12-l2`
(`LAB_LEVEL=2`), built with `--revision` from the commit of this prediction from a clean
`git archive`.  Rows are run with `--cpu 2 --mem 3Gi --full-output`, one batch per level,
ids `cg12-l1-batch` and `cg12-l2-batch`, output under `~/lab-runs/cg12/`.

Changes since cg11: `trusted/mutations/EXPECTED`, `tests/fixtures/expected_l*_cg12.txt`,
`tests/test_mutants.py`, `docs/TWIN.md`, `docs/cg12-mismatches.md` and `tests/test_validator.py`
only.  None of these is copied into the image (`docker/Dockerfile` copies `trusted/model`,
`trusted/tools`, `given`, `trusted/native`, `trusted/renode`, `trusted/node`, `levels`,
`docker/scripts/entrypoint.sh`, `renode/README.md`, `firmware` and `ide/problem`), so the
firmware, references, accepted trees, checks, limits, draws, starter and host suite are the
same as cg11; the cg11 rows and the twin numbers below carry over to these images.

## Rows (predicted exit code, verdict and failing checks)

Level 1 image `cg12-l1`:

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level1 | 1 | 0 | pass | none |
| reference@s1-again | reference/level1 | 1 | 0 | pass | none |
| starter@s1 | firmware (one-client starter, stubs) | 1 | 1 | fail | native-tests (the red host suite ends the run; build and trusted-inputs pass, the other checks not run) |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer (run-completes passes) |

Level 2 image `cg12-l2`:

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level2 | 1 | 0 | pass | none |
| reference@s1-again | reference/level2 | 1 | 0 | pass | none |
| starter@s1 | levels/2/firmware (level 1 reference) | 1 | 1 | fail | queue, broadcast, bad-requests |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer, late-reply, stalled-client, reconnect, queue, broadcast, bad-requests (run-completes passes) |

## Expected evidence

- The two reference seed 1 rows at each level leave `scada.log`, `panel.log`, `fridge.log`,
  `rack.log`, `frames.txt` and `gw.log` `cmp`-equal (same image, same seed, serial execution).
- Renode wall seconds: level 1 about 85 to 106 s per reference/silent row and about 27 s for
  the starter (cg11 measured 94, 85, 27, 92 s); level 2 about 115 to 160 s (cg11 measured
  139, 138, 130, 115 s).
- `docs/cg12-prediction.md` is committed alone; the two `lab build` images from that commit
  and the two `lab batch` pods follow.
