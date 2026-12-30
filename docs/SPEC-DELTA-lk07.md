# What lk07 measured against its brief and the SPEC

No sentence of the SPEC, `link.py`, `judge.py`, `checks.py` or the verdict code was changed.
Runs are under `~/lab-runs/lk07/`; the report is `~/lab-reports/20261226/lk07.md`.

## Budgets: 20 s and 40 s, not the predicted 30 s and 70 s

D3's rule is three times the most processor seconds the level's reference used on its image over
seeds 1 to 20, rounded up to the next 10 s. Through the image (`grade.py` and `labkit.resc.run_renode`)
the reference used at most **6.180 s** at level 1 and **12.323 s** at level 2 (`lk07-ref-l1-20`,
`lk07-ref-l2-20`), so the rule gives **20 s** and **40 s**, ratios 3.24 and 3.25. The brief's 10.00
and 22.25 s from `lk06` came from `run_cluster.sh`'s `/usr/bin/time` around Renode started with
stdin from `/dev/null`: that console mode spends about 1.6 CPUs on the same reference (`lk06-p4l1`
wall 5.95 s, user+sys 9.88 s), while `run_renode` holds stdin open with `--plain` and measures about
one CPU (the same seed 1 takes 6.0 s CPU, 5.7 s wall; `lk07-cal-l1-ref`, `lk07-ref-l1-20`). The wall
limit stays 120 s.

## Prediction against the first build and first pod (`docs/lk07-prediction.md`, mtime 07:28:59, sha256 `6083f1a02f6e0919c2f80f4c350b6f5b13f26ed8d07fc41e6047c1d95671111d`)

First `lab build` started 07:36:21 (7 min 22 s after the prediction; the record files are
`20261230T053621Z`, last written 07:37:22); the first pod `lk07-cal-l1-ref` had `container_started`
07:39:04 (10 min 5 s after). The prediction's calibrations, graded starter rows, `ML_RUN_ANYWAY`
table (20 of 20 predictions matched the counts) and page equality held. Wrong:

- **Budgets** predicted 30 / 70, measured 20 / 40 (above).
- **Image size** predicted base plus under 100 MiB, about 4.2 GB; both images are 9.4 GB unpacked
  (8.9 GiB; `lk07-size-l1/l2`), the base tag itself being much larger than guessed. The two images
  differ by 162,226 bytes unpacked.
- **Never-sleeping level 1** predicted void (stop past half at about 6.3 virtual s under a 30 s
  budget); under its 20 s budget the poll-loop reference finishes the whole 7.9 s plan at only
  17.8..18.5 s of processor time and **passes 22/22** (`lk07-spin-l1`, `lk07-batch-l1`).
- **Never-sleeping level 2** predicted a stop near 14.8 virtual s under 70 s; the 40 s budget stops
  it much earlier, at 3.1..3.2 virtual s of 34.3 s (about 9 %), because the level 2 poll loop calls
  `ml_now_us()` three times per iteration. The verdict is still **fail** `run-completes` (stopped
  before half the plan), exit 1, 14 checks not run (`lk07-spin-l2`, `lk07-batch-l2`).

## Image layout and `grade.py`

- `grade.py` sets `ML_HUB` to `HARNESS/model` before importing `checks`/`judge`/`gen_plan`, because
  in the image the model is at `/workspace/harness/model/link.py` while `judge.py`'s `ROOT` is
  `/workspace` and its fallback would look for `/workspace/trusted/model/link.py` (absent) or the
  hub (absent). It passes `CPU_BUDGET_S[LEVEL]` to `run_renode`; nothing of the verdict changed.
- The Dockerfile builds `harness/given/` from `firmware/` by deleting `tests/` and the two student
  sources (the same content `stage.sh` produces at `trusted/given`), copies only
  `trusted/{tools,model,native,renode}` into `harness/` (no `trusted/smoke/`), excludes
  `reference/`, `tests/`, `docs/`, `trusted/smoke/` and `.git-credentials` in `.dockerignore`, and
  makes `harness/` root-only (`chmod -R go-rwx harness`).
- `levels/2/firmware/` holds only `src/`, so the level 2 image overlays it on `firmware/` as
  `firmware_seed/` instead of replacing the tree; its statement `levels/2/problem/problem.md`
  replaces `problem_seed/`. Level 1 uses `firmware/` and `ide/problem/problem.md`. Both statements
  are the one-line placeholder `statement: next build step`.
- The old RP2040 blueprint `run.sh` and `renode/run_test.resc`, `renode/run_metrics.resc` were
  **removed** and `renode/README.md` describes the STM32F4 and the reader's register window instead
  of adding a participant run script (the brief allowed either). The image's `/workspace/harness`
  holds no `reference/` tree.

## `scenario.yaml`

`checks` follow the ids the validator emits (`build`, `host-tests`, `trusted-inputs`,
`run-completes`, then `checks.TABLE`'s functional checks in its order). `trusted-inputs` is emitted
by `labkit.sandbox.Manifest.check`; `checks.py`'s `TABLE` does not list it and could not be changed,
so `scenario.yaml` names it so the measured baseline `[build, trusted-inputs]` is valid. The
starter passes exactly those two checks on all 20 seeds of each level. `evidence_files` is
`[reader.log]`.