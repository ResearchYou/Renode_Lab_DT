# What the next image tag must bring

Known faults in files of images `gv04-l1` and `gv04-l2` (commit 38da2f3). None changes a verdict, so none is worth a tag of its own.
A new tag makes every row on gv04 void as evidence: take all of these together.

| File | Now | Change | Check |
|---|---|---|---|
| `trusted/tools/checks.py`, `_heard` | the announcement counts as heard from 6 dB below the exact one. A cabinet that plays exactly half as loud misses that by 0.02 dB and reads "the announcement before the silence was not played" | 10 dB in place of 6 | `output_halved` in `tests/mutations/EXPECTED` loses `idle-noise` (level 1); `predict.py --level 1` agrees |
| `trusted/tools/grade.py`, `main` | `run.matrix_only` is written only when `GV_RUN_ANYWAY=1` | the contract wants it in every run: `matrix_only=""` in a graded one | a case in `tests/test_grade.py` for both values |
| `tests/mutations/pack.py` (not in the image) | every `starter` row sets `GV_RUN_ANYWAY=1`, so a flight holds no starter as a participant's evaluation grades it; for gv08 it was flown by hand (`~/lab-runs/gv08starter`) | one row `starter-graded@s201` without the switch, with its line in `EXPECTED` | gate item (f) passes from the flight alone |
