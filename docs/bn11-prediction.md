# bn11 prediction (written before any pod, at e3e84525 plus the bn11 edits)

## What labkit 1.10.0 changes for rows that end at the processor budget today

From `trusted/mutations/EXPECTED` and `docs/MEASUREMENTS.md` (the `tk09-final-l1/l2` table), only
one existing row reaches its processor budget: `never_sleeps_yield` at level 1. It is the retry-loop
variant with `k_yield`, stopped at the 50 s budget at 1.0 s of the 8 s plan, with no busy share read
(exit 152, 50.044 processor s), and it already fails `run-completes` and `idle`. labkit 1.10.0 keeps
it the firmware's by the first rule (no pace mark read and less than half of the plan reached), so
predict the same verdict, the same two failed checks and a budget stop near 50 s. At level 2 the
same row reaches the busy limit at 2.6 s of 26 (exit 155, 94.9 processor s), not the budget, and is
unchanged; `never_sleeps` and `never_sleeps_register` reach the busy limit at 1.6 s (L1) and 2.6 s
(L2), and `jump_to_nowhere` stops on the CPU abort, so 1.10.0 changes no EXPECTED line of an existing
TurnKeeper row. Under 1.10.0 the early-awake rule (busy above half at a mark) now also makes a
budget stop with a 50 to 90 % busy share the firmware's instead of the machine's; that is the same
`idle` rule TurnKeeper already had and it changes no row above.

## The two new rows: `reset_loop_late` at both levels

Both patches reset the processor without end from about two thirds of the plan on: at 5.3 s of the
8 s level 1 plan and at 17.3 s of the 26 s level 2 plan. The count of elapsed virtual time lives in
`__noinit` RAM so that it survives the warm reset: Renode keeps RAM over a warm reset, as measured
in the factory (`cz-flash-reset1` to `cz-flash-reset3`, `factory/results/LEDGER.md`: `cpu Reset`
keeps a `__noinit` canary across resets, counted 1, 2; SkyPatch `sp-08` measured the same across
`machine Reset` reloading the bootloader). TurnKeeper's run script defines no reset macro that loads
the ELF over the RAM, and `SYSRESETREQ` (the write to `0xE000ED0C`) asks for a warm reset, so predict
the count is kept and every boot after the threshold resets again at once.

Predict both rows `always=run-completes`: the run reaches the budget (50 s L1, 150 s L2) with every
pace mark before the loop asleep (reference busy about 2 %), the open last slice costs at least half
of the budget and more than five times the dearest finished slice, so labkit 1.10.0 blames the
firmware and names the reset loop. The last pace mark before the stop should be 4.8 s (L1) and
15.6 s (L2), and `idle` should pass because the last STAMP is before the reset loop or its load is
under half. If a pod is not free, these two rows are named as not flown; their EXPECTED lines are by
this prediction.

## Reference bus log

The reference firmware and its two files do not change in bn11. Predict the reference's `bus.log`
at seed 1 (and 2) is byte for byte the one flown on `bn10-l1`/`bn10-l2` (`~/lab-runs/bn10mx`), with
the set of `LOAD` lines included: the base image takes labkit 1.10.0, which adds the late-slice
fields to the run metrics but writes no new line to the bus log.

## What flew (added at the review, 1 January 2027)

The prediction was wrong in two places.

1. *A reset restarts the processor.* It did not: without a reset macro Renode's processor stands still at address 0. The
   first repair saved and loaded the whole RAM through the monitor's Python at every reset, 1.1 s of processor time each, and
   with it both rows failed as predicted. They measured the macro. With `RESET_MACRO` (20 ms a reset, RAM kept by Renode
   itself) the same firmware was **void at both seeds of both levels** on labkit 1.10.0 (`bn11rev-l1`, `bn11rev-l2`): the loop's
   cost lies in the slice it begins in and in the open one, and neither alone was half of the budget.
2. *labkit 1.10.0 blames the firmware.* labkit 1.11.0 does, from the slice on at which the run turned dear
   (`bn11rev-d1`, `bn11rev-d2`).

Found on the way: the processor's instruction count starts at zero at every reset, so a loop could hide from `idle`
behind a reset at the right moment. `BusPeer.Load` adds up and takes a 100 ms step with a reset in it as busy. The
reference's `bus.log` is the same to the byte as on `bn10`.
