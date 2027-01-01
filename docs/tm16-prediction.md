# tm16 prediction (before the rows fly)

Kit base is `kit1.12.0` (labkit 1.12.0). `grade.py` keeps `renode_slice_cpu_a/_b`,
`renode_open_cpu_a/_b` and `renode_slice_busy_a/_b` beside `renode_busy_a/_b`, and no
budget, limit, weight, stimulus or check verdict changed.

## Rows that end at a budget today (kit 1.9.0 -> 1.12.0)

- `poll_yield`, both levels: awake above 0.5 at the last mark and stopped by the processor
  budget before half of the plan. Already failed `run-completes` on 1.9.0 (pace 1.0 for an
  awake firmware). On 1.10.0 to 1.12.0 the kit's awake rule fails it first with "The firmware
  was awake and used the budget itself"; the 1.12.0 `fell_awake` rule is later and does not
  change the verdict. Still `always=run-completes`.
- `uart_flood`, both levels: stopped at the processor budget with its busy share above 0.5.
  Same as today: `run-completes` fails, not void. Its text may name the awake rule instead of
  the half-plan rule; the verdict does not change.
- `spin_spi`, both levels: stopped by the 64 MiB output limit, not the budget; unchanged,
  `run-completes` fails.
- `jump_to_nowhere`, both levels: CPU abort, unchanged, `run-completes` fails.
- `polling`, both levels (accepted): reaches its end marker, so the run is complete and no
  1.10.0 to 1.12.0 rule (which are read only after `cpu_exceeded`) can touch it: passes, as
  awake as it is. Pinned by `test_t11` in `tests/test_run_end.py`.

## The two new rows at each level

Both start inside a slice (not at a mark): level 1 at 6667 ms of run A's 10 s plan (between
the 6 s and 7 s marks), level 2 at 20000 ms of run A's 30 s plan (between the 18 s and 21 s
marks). Run B is 2 s and finishes normally; run A is stopped by its processor budget.

- `loop_late`: from that moment the reference waits in a loop that calls `k_yield()`. Such a loop costs about 60
  processor seconds a virtual second (`poll_yield`, tm15: 120 s for 2 s), so at level 1 the 113 s that are left last for
  two of the 3.3 virtual seconds, at level 2 the 295 s for five of ten. The processor is awake in every slice from there
  on and these cost over half of the budget: 1.11.0 `turned_dear` or 1.12.0 `fell_awake` fails `run-completes`.
  Prediction: `always=run-completes`, `sometimes=-`. A loop that only reads the clock would not do: it costs 3 s a virtual
  second (`polling`, tm15: 33 to 35 s for 10 s), so the run reaches its end at a tenth of the budget and fails for the
  lines that are missing, not for the budget.
- `reset_loop_late`: from that moment the reference writes `SCB->AIRCR` (0xE000ED0C), and again as the first thing after every
  boot; the time lives in `__noinit` RAM. A reset costs about 20 ms of processor time and under a millisecond of
  virtual time (TurnKeeper: 1019 resets in 0.2 s), about 100 s a virtual second: the budget is gone within one second at level
  1 and three at level 2, and 1.11.0 `turned_dear` fails `run-completes`. Were the reset asked for only after the chip's
  reset, identity and PROM, each round would take several milliseconds and the run would reach its end.
  Prediction: `always=run-completes`, `sometimes=-`.

Neither new patch changes the host suite (`host-tests` stays green); the pack flies them like
`poll_yield`, at seeds 1 and 2 with `TM_RUN_ANYWAY=1`.

## Reference logs

The reference firmware is unchanged, and `gen_resc.py` only adds the reset macro after
`LoadELF` (the reference never asks for a reset). The reference's trusted logs at seed 1
(`tm24-a.log`, `uart-a.log`, `tm24-b.log`, `uart-b.log`, both levels) stay byte for byte
those of `tm15`. `grade.py` only adds slice numbers to `run` in `results.json`; no check's
verdict changes on any log.
