# For the next image (tc15)

- **labkit 1.17.0** with `awake=0.75`: the reference is busy 54 to 56 % of the time, and the kit takes more than half for awake. Until then a loop that
  begins late is "not judged, run it again" each time. Rows `loop_late` and `reset_loop_late` at each level, a reset macro, `results.not_shown`,
  `results.build_errors`.
- **Budgets**: three times the dearest accepted run is 90 s at level 1, 90 s at level 2 and 110 s at level 3 (`poll_sleep`: 27.7, 27.1 and 36.1 s on
  `tc14`; the budgets are 60, 50 and 80 s, set by the reference alone).
- **No fault by the clock** (rule 10e of the contract): does a program pass level 3 that cuts the stuck job by the time of the run? Ask it with `w392`.
- The tests of this tree pass with labkit 1.9.0. With 1.17.0 `test_t9_a_budget_stop_with_every_share_under_the_limit_is_void` fails, because the kit has
  learnt to blame such a run; it changes with the move.
