# What pb06 measured against its brief and the SPEC

No sentence of `parti.py`, `judge.py`, `checks.py`, `PartiBench.cs`, the references, the starters
or the verdict code was changed; no check was tuned. Runs are under `~/lab-runs/pb06/`; the report
is `~/lab-reports/20261226/pb06.md`.

## Prediction against the measurements

The prediction (`docs/pb06-prediction.md`, written 01:15:24 before the first `lab build` at
01:16:21) gave:

- **Budgets**: predicted 30 s and 60 s from predicted maxima 9.7 and 19.0 s. Measured maxima on
  `pb06a-*` seeds 1..20: **8.868 s** (level 1, seed 1) and **18.051 s** (level 2, seed 3); 3x is
  26.604 / 54.153 s, rounded up to the next 10 s gives **30 / 60 s**, as predicted. The seed-1
  calibration CPU times (9.609 / 17.968 s) matched the predicted ranges (about 9-10 / 17-19 s).
- **Calibration and `cmp`**: predicted both references pass (25/25, 39/39), both starters fail at
  `host-tests` with 2 points, and the seed-1 `bench.log` `cmp`-equals pb05's. All matched: pass
  25/25 and 39/39, starter rows 2/25 and 2/39, `cmp` equal (md5 `37146d4e4797` and
  `93a1e22d398f`).
- **Whole-evaluation wall**: predicted 35..40 s / 55..60 s; measured 47..51 s (level 1 reference
  rows, pod `pb06-all-l1`) and 52..72 s including calibration rows on `pb06a-*`; all well under
  the old 300 s.
- **Never-sleeping rows, level 1**: predicted all three rows stop before half the plan with fail
  through `run-completes`. Measured on `pb06b-l1`: `mailbox` and `clock` **passed 25/25** after
  the full plan at 19.386..20.024 s of processor time under the 30 s budget (a busy supervisor
  loop costs only about 3.1 processor seconds per virtual second, not 25), and `plugin` finished
  the full plan at 21.821 / 23.302 s and failed the eight checks that need the plugin to run
  (`unprivileged`: "job 1: the plugin was not run"; `honest`: "job 1 never answered"). None was
  stopped.
- **Budget move**: because `spin-clock-l1` seed 1 passed with only 30 / 20.024 = 1.498x room
  (under the required 1.5x), and at level 2 the same poller over a 22.6..23.2 s plan would need
  about 72..74 s (more than the 60 s first budget, so it would be stopped in the second half and
  run void), the budget moved once to **40 s** (level 1, factor 1.998 on the worst correct row;
  40 / 23.302 = 1.716 on the failing plugin row) and **140 s** (level 2, factor 140 / 74 = 1.89;
  even the tighter plugin loop at 3.70 s per virtual second gives 140 / 86 = 1.63), with wall
  limits 120 s and 420 s (three times each). Images `pb06c-*` were built with that grade.py.

## Image layout

`docker/Dockerfile` starts from `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.1`
with one `ARG LEVEL`; copies only `trusted/{tools,model,native,renode}` into root-only
`/workspace/harness`, removes `stage.sh`, `run_cluster.sh`, `typed_lines.py` and
`flown_margins.py`; builds `harness/given/` from `firmware/` without `tests/` and the two student
sources; seeds level 1 from `firmware/` and level 2 by overlaying `levels/2/firmware`; replaces
the statement with `levels/2/problem` for level 2; and compiles `PartiBench.cs` once in the build
(`PARTIBENCH-OK`). `.dockerignore` keeps `reference/`, `tests/`, `docs/`, `trusted/smoke/`,
`.git-credentials` and caches out of the build context. The old RP2040 `run.sh` and two `.resc`
scripts are removed; `renode/README.md` describes the STM32F4 and the bench registers. The two
problem files are the one-line placeholder `statement: next build step`.

## `scenario.yaml`

`checks` are the validator ids in `checks.py`'s table order (19 ids); `levels` 1 and 2; measured
`baseline` `{1: [build, trusted-inputs], 2: [build, trusted-inputs]}` on the measured seeds (level
1 seeds 1..20; level 2 seed 1 in calibration, the 20 rows were pending); `evidence_files:
[bench.log]`.

## Limits

`grade.py` sets `CPU_BUDGET_S = {1: 40, 2: 140}` and `WALL_LIMIT_S = {1: 120, 2: 420}` (first
built and flown as 30 / 60 and 90 / 180 on `pb06b-*`), keeps the `PS_WALL_LIMIT_S` and
`PS_CPU_BUDGET_S` overrides, and changes nothing of the verdict. `tests/test_grade.py` checks
the new limits.

## Listing notes

`pb06-listings-l1` shows 0 harness files readable by uid 61234 and no `.git-credentials`,
`firmware-l1`, `firmware-l2` or `*reference*` path under `/workspace`. `find / -name smoke` finds
the base Zephyr tree's unrelated `/opt/zephyrproject/zephyr/tests/boards/intel_adsp/smoke`; the
image has no `trusted/smoke`. The level 1 starter has 0 `TODO(level 2)` lines; the level 2
starter has 2 in `ps_pure.c` and 4 in `supervisor.c`. `pb06-listings-l2` shows 0 harness files
readable by uid 61234, 21 harness files as root, 27 files on the participant surface outside
`harness/` (28 with the listing), and no `.git-credentials` or `firmware-l*` path.
