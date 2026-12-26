# tm05 variant flight vs EXPECTED

Flight: every run-only variant, both levels, seeds 1 to 40 (32 named variants: 12 L1
run-only + 1 L1 starter + 1 L1 accepted, 15 L2 run-only + 1 L2 starter + 2 L2 accepted;
1280 two-run evaluations). Prediction committed at 2026-12-26 17:48:06 +0200 as
`2af2e391` (`EXPECTED` + `docs/tm05-prediction.md` alone); the first variant flight
started at 2026-12-26 17:48:18 +0200 and the sweep finished at 17:55:52 (453.7 s).

Mismatches between prediction and flight: **0**. No `EXPECTED` row needed correction
after the flight; the `EXPECTED` committed before the flight is the final one.

- Rows with a non-empty `always=`: 12/12 at level 1, 15/15 at level 2 (all run-only
  rows); every `always=` id failed at 40/40 seeds in both levels.
- Rows with `sometimes=`: 0 at level 1, 0 at level 2. No row fails on only some seeds;
  the old PROM dependence is gone because run A always has a good PROM and run B always
  has the bad one.
- Checks failing outside `always=` and `sometimes=`: 0 at any seed.
- Void seeds (exit 3): 0; every mutant row exited 1 at all 40 seeds, the accepted
  alternatives exited 0 at all 40 seeds.
- Rows not caught on every seed: none (the rows reported at the top in tm04, including
  `prom_crc_unchecked` and `bad_prom_no_fault`, now fail `prom-crc` on every seed by
  run B; `no_wait`, `t_at_busy_done`, `sleep_after_work`, `two_frames`, `hardcoded_cal`,
  `wrong_period_110ms`, `fifo_per_sample`, `overrun_ignored`, `drain_delayed_6ms`,
  `fifo_out_of_order`, `fifo_drop_one`, `fifo_dup_last`, the three `por_*` rows,
  `start_delayed_150ms` and `irq_not_used` now fail their own check on every seed in
  run A).

Mismatch cause counts: prediction wrong 0, check wrong 0, variant wrong 0, model
wrong 0.

The three "uncertain predictions" listed in `docs/tm05-prediction.md` all resolved as
predicted: `no_wait` fails only `busy-read`; `two_frames` fails only `raw-one-frame`
and `line-values`; `no_retry` fails its seven checks including `boot-retry` and does
not fail `fifo-overrun`; `por_print_always` fails only `por-recovery`.