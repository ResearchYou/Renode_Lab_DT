# cg11: prediction of the eight cluster rows

Written before the first row of the cg11 batches.  The images are `renode-lab/coldgate:cg11-l1`
(`LAB_LEVEL=1`) and `renode-lab/coldgate:cg11-l2` (`LAB_LEVEL=2`), built with `--revision` from
the commit of this prediction (its parent changed only the two statements and tests, not the
image content: `firmware/`, `levels/2/firmware/`, `reference/`, `accepted/`, `trusted/` and
`docker/` are unchanged since cg10).  Rows are run with `--cpu 2 --mem 3Gi --full-output`, one
batch per level, ids `cg11-l1-batch` and `cg11-l2-batch`, output under `~/lab-runs/cg11/`.

Changes since cg10: only the two statements (plain wording, log field and request kind tables,
the level 1 unit range paragraph), `tests/test_statement.py` and the fixture of reference log
field names.  The reference, accepted trees, mutants, checks, limits, draws and EXPECTED did
not change; the twin numbers and expected verdicts reuse cg10.

## Rows (predicted exit code, verdict and failing checks)

Level 1 image `cg11-l1`:

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level1 | 1 | 0 | pass | none |
| reference@s1-again | reference/level1 | 1 | 0 | pass | none |
| starter@s1 | firmware (one-client starter, stubs) | 1 | 1 | fail | native-tests (the red host suite ends the run; build and trusted-inputs pass, the other checks not run) |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer (run-completes passes) |

Level 2 image `cg11-l2`:

| label | tree | seed | pred exit | pred verdict | pred failing checks |
|---|---|---:|---:|---|---|
| reference@s1 | reference/level2 | 1 | 0 | pass | none |
| reference@s1-again | reference/level2 | 1 | 0 | pass | none |
| starter@s1 | levels/2/firmware (level 1 reference) | 1 | 1 | fail | queue, broadcast, bad-requests |
| silent@s1 | silent gateway (sleeps) | 1 | 1 | fail | two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer, late-reply, stalled-client, reconnect, queue, broadcast, bad-requests (run-completes passes) |

## Expected evidence

- The two reference seed 1 rows at each level leave `scada.log`, `panel.log`, `fridge.log`,
  `rack.log`, `frames.txt` and `gw.log` `cmp`-equal (same image, same seed, serial execution).
- Renode wall seconds: level 1 about 100 to 106 s per reference/silent row (cg10 measured
  99.2 to 105.5 s), level 2 about 120 to 160 s (cg10 measured 115.9 to 157.5 s); the two
  starter rows fail the host suite before Renode (about 31 s at level 1; level 2 starter runs
  Renode and fails `queue`, `broadcast`, `bad-requests`).
- `docs/cg11-prediction.md` is committed alone; the two `lab build` images from that commit
  and the two `lab batch` pods follow.