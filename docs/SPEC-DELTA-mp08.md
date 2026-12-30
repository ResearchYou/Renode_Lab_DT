# What mp08 measured against its brief and the SPEC

No sentence of `panel.py`, `judge.py`, `checks.py`, `PanelPlant.cs`, the references, the starters
or the verdict code was changed; no check was tuned. Runs are under `~/lab-runs/mp08/`; the report
is `~/lab-reports/20261226/mp08.md`.

## Host suite against other correct designs (D1 to D3)

- `trusted/native/driver.c`: `debounce_step` now passes a local `uint8_t out` to
  `mp_debounce_step` and updates `debounce_out` only when the call returned true, so the second
  returned value is the last accepted output (0 before the first) even when a correct design
  writes `*out` on a false call (D1). The expected values and every case of `suite.py` are
  unchanged.
- `firmware/include/mp_pure.h`: comments over `mp_debounce_step`, `mp_decode_step`,
  `mp_alarm_true` and `mp_priority` now state the facts D2 lists (30 ms from the first call that
  saw the value, accepted at exactly 30000 us; A bit 0, B bit 1, clockwise states 0, 2, 3, 1, 0,
  ±1, 0 for no change and both lines at once; cond 0..3 and true at/beyond the trip value;
  priority index with occlusion before air, -1 when none). No prototype, struct or code changed.
  The image's `given/include/mp_pure.h` carries the new file (listing check count 1).
- `tests/data/pure/` holds six complete correct `mp_pure.c` designs, each 20 of 20 draws pass:
  `table16.c` (16-entry decode table); `gray_diff.c` (Gray index and difference mod 4);
  `deb_write_every.c` (writes `*out = raw` on every call, exercising D1);
  `deb_clear_time.c` (stores the change time and clears it on the accepted return);
  `switch_thresholds.c` (trip thresholds written in a `switch` without tables);
  `priority_if4.c` (priority as four `if`). Three wrong ones fail 20 of 20 draws:
  `wrong_no_debounce.c` (accepts every change), `wrong_decode_reversed.c` (signs swapped),
  `wrong_threshold_gt.c` (`>`/`<` for `>=`/`<=`). No host case was changed or removed; the
  whole suite (`tests/test_host_designs.py`) passed 14 tests in 25.48 s after the additions.

## Prediction against the first build (`docs/mp08-prediction.md`)

The prediction and `~/lab-reports/20261226/mp08-prediction.md` have mtime
2026-12-30 11:26:36 +0200, sha256 `a1091f24b430f35ac10960de1b84a94a865b8cc08d31cfa852730314c5285109`,
not edited after writing. First `lab build` began 11:27:32 (56 s after the prediction; record
`20261230T092732Z`). Matched: both calibrations (17/17 and 36/36; `cmp`-equal `panel.log` md5
`d838c54bf5ee...`), the starter rows and level 2 starter baseline, the level 2 `MP_RUN_ANYWAY=1`
per-check pass table (20 of 20 for the eight passing checks, 0 for the nine failing ones), the
image size guess (about 9.4 GB unpacked), the two seed-1 repeat pairs and `cmp` against mp07.
Wrong:

- **Budgets**: predicted 40 s at both levels (max 10.9 / 11.1 s); measured max processor
  13.679 s (seed 20) and 13.711 s (seed 15), so 3x is 41.037 / 41.133 s and the next 10 s is
  **50 s** at both levels.
- **Whole-evaluation wall**: predicted about 28 / 29 s; measured 40..48 s a row (the Renode
  flight itself is 10.4..13.9 s). The wall limit is 240 s since the review.
- **Level 1 starter not-run count**: the prediction wrote "the 5 run checks"; there are 6
  (`run-completes`, `encoder`, `step`, `status`, `alarm`, `priority`), all not run after
  `host-tests` fails.
- **Never-sleeping rows**: predicted stopped at about 2.3..2.7 s of 20.7 s, fail through
  `run-completes`, about 2.9 GiB peak; measured level 1 **passes** 17/17 at 48.706 / 48.722
  processor seconds under the 50 s budget (Renode wall 49.5 / 49.1 s), and level 2 is stopped
  at **19.7 s of 20.7 s** after 50.051 / 50.091 processor seconds and ends **void** (not fail);
  pod peak memory was 897.7 / 878.9 MiB. The review raised the budget to 80 s for this
  (`docs/MEASUREMENTS.md`).

## Image layout

`docker/Dockerfile` now starts from `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.7.0`
with one `ARG LEVEL`; it installs util-linux, procps, gcc and libc6-dev; copies only
`trusted/{tools,model,native,renode}` into root-only `/workspace/harness`; builds
`harness/given/` from `firmware/` without `tests/` and the two student sources; seeds level 1
from `firmware/` and level 2 by overlaying `levels/2/firmware/src` on `firmware_seed/`; replaces
the statement with `levels/2/problem` for level 2; and compiles `PanelPlant.cs` once in the build
(`PANELPLANT-OK`). `.dockerignore` keeps `reference/`, `tests/`, `docs/`, `trusted/smoke/`,
`.git-credentials`, `output/`, caches out of the build context. The old RP2040 `run.sh` and
`renode/run_test.resc` / `renode/run_metrics.resc` were removed and replaced by `renode/README.md`
for the STM32F4 and `PanelPlant`'s register window. The two problem files are the one-line
placeholder `statement: next build step`.

## `scenario.yaml`

`checks` are the validator ids in `checks.py`'s table order with `trusted-inputs` after
`host-tests` (18 ids); `levels` 1 and 2; measured `baseline`
`{1: [build, trusted-inputs], 2: [build, host-tests, trusted-inputs, run-completes, encoder,
step, status, priority]}` (the same on every seed of 1 to 20); `evidence_files: [panel.log]`.

## Limits

`grade.py` sets `WALL_LIMIT_S` default 240 and `CPU_BUDGET_S = {1: 80, 2: 80}`, passed per level
to `run_renode` (120 and 50 on the images `mp08c-*` and `mp08d-*`). Nothing of the verdict changed; `tests/test_grade.py` checks the new limits.