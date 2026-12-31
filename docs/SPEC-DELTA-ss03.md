# ss03: build step 2 first half (SPEC-DELTA)

Decisions made where the brief or SPEC left a choice; every number below comes from the runs
in `~/lab-reports/20261226/ss03.md`.

| # | Decision | Choice | Why / evidence |
|---|---|---|---|
| D1 | Interface trimmed | `ss_deadline_us`, `ss_stop`, `ss_answer` removed from `ss.h`, `firmware/src/ss_pure.c`, `firmware/src/slidestage.c` and the smoke; the smoke keeps `static void ss_stop(void)` (with a forward declaration, needed because the header no longer declares it) and calls `ss_bench_answer` directly; the smoke's `ss_answer` wrapper is removed. | The reference never calls `ss_deadline_us`; only the student's own code would call `ss_stop`/`ss_answer`; the harness uses `ss_bench_take_stop` and `ss_bench_answer`. `tests/test_interface.py` checks every remaining student name is defined and called. |
| D2 | `ss_move_shape` return | Type changed from `bool` to `void`; no caller read it (main.c, smoke, driver all ignore it). | Brief D2 says change its type to `void` if nothing uses it. Counts and `v_peak` (±1) are judged on 0..5000 with the limits and the calibration set; total 0 judges only the three counts. |
| D2 | Odd triangular move | `n_up = n_down = total/2`, `n_cruise = total % 2`, `v_peak = isqrt(v0^2 + 2a*n_up)` (matching the smoke/reference); all five accepted designs and the smoke agree. | SPEC section 7 "an odd step is one cruise step at v_peak"; one-step move interval 10 000 us at v0=100. |
| D2 | No exact ties in `um_to_steps` | 83 is odd, so `um*8/83` never has fractional part 1/2; the three drawn "ties" are the two integer um values on either side of a drawn half-step boundary, both signs. `steps_to_um` has exact ties when `steps = 4 mod 8`; the 8 drawn to_um cases include two positive and two negative exact ties so half-up-vs-away-from-zero is always caught. | Rounding ties away from zero per SPEC section 7. |
| D3 | Interval judging | The suite computes the exact real interval with `Decimal` (prec 60): ramp `(sqrt(v0^2+2a(k+1))-sqrt(v0^2+2ak))/a * 1e6`, cruise `1e6/v` for both the real peak speed and the shape's `v_peak`, down the ramp in mirror order; a return within 10 us passes. The shape passed to `ss_interval_us` is always the suite's own. | D3: timer resolutions 1..10 us and rounding must all pass. Largest |stage.py scaled-root - Decimal| over k=0..4999 of both limit sets and the cruise values is 0.49994 us; largest errors of right_a..e are 0.5966, 0.4999, 0.5724, 0.9998, 0.4999 us. |
| D4 | `checks.py` | Table in SPEC section 5 reading order, weights equal `stage.WEIGHT`, sums 23 (level 1) and 35 (level 2); `rows(lines, plan)` calls `judge.judge` once and reports the first reason per failed check. | Accepted CargoLog pattern; `judge.py` has `judge(lines, plan)` rather than `judge_run(directory)`. |
| — | Sample suite answers | `firmware/tests/test_pure.c` uses only known answers on which all five accepted designs and the smoke agree (24 cases); interval answers are the first ramp step 6180 us, cruise 526 us and one-step 10 000 us. | SPEC section 7 known answers; right designs differ by up to 1 us on some calibration ramp steps so those are not exact known answers. |

## Findings

1. A level-2 log without a home's answer made `evaluate` in `trusted/model/stage.py` raise a
   `TypeError` (the position zero is unknown until a home is answered). It now fails the moves
   that follow under `position`; `tests/test_void.py` removes a home's answer too.
2. SPEC section 4's "changes of direction 2 / 6" is summed over both axes: every level-2 plan has
   5 on x and 1 on y. `tests/test_plan_range.py` counts per axis, like `stage.situations`.
3. SPEC section 7 listed the three functions of D1; it no longer does.
4. The participant's sample suite takes `v_peak` 1 either way and an interval 10 us either way,
   as the grader does: a right answer rounded up must not fail at home and pass on submission.
