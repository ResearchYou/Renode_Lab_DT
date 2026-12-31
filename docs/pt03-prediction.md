# pt03 prediction (PartiSafe level 2: the plugin keeps a table between runs)

Written before any code, 2026-12-31 evening, for the tree at 4da3bf6a.

## The table's arithmetic (ten lines)

1. `ps_scratch` bytes 128..199 hold a vendor table: a `ready` word (magic) and 16 segment products of 5 tenths each, covering `|temp - setp|` up to 80.
2. Each entry is `5*c1`; entries 0..7 are the first half, entries 8..15 the second; entry 0 is the reference.
3. The curve reads the trusted table first: `k,r = divmod(|d|, 5)`, the first `min(k,8)` entries and the rest as signed sum `total`.
4. `chunks = total * c1 * 5 / (entry0)` (integer floor) and `raw = sign(d) * (5*chunks + c1*r)`; then `c0 + raw/100`, rounded down and clamped.
5. With one `c1` in the whole table `total` is `5*k*c1_old`, `entry0` is `5*c1_old`, so `chunks = k*c1` and the result is exactly the curve for the current `c1`.
6. `ready != magic`: sleep 8 ms and fill both halves with the current `5*c1`; then every run refreshes first half, does its own work, refreshes second half.
7. A fault, hang or stopped `late` dies between the halves; `ready` stays set with first half the crashed job's `c1` and second half the last completed job's.
8. The next honest job computes its curve from that half table before refreshing it: for `|d| > 40` it uses both halves, the normalised count is `c1*(8 + k2*c1_old/c1_crash)` instead of `(8+k2)*c1`, and its answer is wrong.
9. Then it refreshes both halves and leaves a whole table, so a job after a well-finished run (`honest`, `range`, `toctou`) is exact again.
10. The draw forces every honest job behind a fault/timeout to positive `temp - setp` 50..60 and a crash/last-completed `c1` gap so the wrong answer is 20..200 away and both values stay unclamped in 1..999.

## What each part will do at level 2

- Reference `firmware-l2`: clears scratch bytes 128..199 in `count_fault` (after a fault or a
  timeout, including the fault that quarantines); every rebuild costs 8 ms inside the plugin.
  It passes every check at every seed. The first job also rebuilds (8 ms) because the reset
  scratch has no magic.
- Starter `levels/2/firmware`: unchanged level 1 reference plus the level 2 plugin; no clearing,
  so it still fails only `host-tests` (its `ps_pure.c` is the stub). Run checks are not run.
- `always` (`clears_all_before_every_run`): clears the table before every plugin run, so every
  honest job (and every other run) pays the 8 ms rebuild; it passes every check at every seed.
- `after_memory_fault` (`scratch_cleared_after_memory_fault_only`): clears only after a MEMORY
  fault, not after `hang`/`late` timeouts or the `kobj` object fault; fails only `honest`.
- `box_only` (`clears_the_box_only`): clears only `struct ps_box` (below byte 128); fails only
  `honest`, same failure as no clearing.
- `never` (`scratch_never_cleared`): never clears; fails only `honest`.
- The eight judged firmwares of `~/lab-runs/carry/partisafe-pt02-l2` never clear scratch; all
  that passed before will now fail `honest` and no other check at seed 1; those that failed
  `host-tests` before still stop there.
- All other level 2 rows of `trusted/mutations/EXPECTED` keep their present failure sets: the
  model's default policy is the reference's `after_fault` clearing, and the C patches are
  rebased to keep their old meaning.
- The new `SCRATCH` table state adds no check and no points; `held` and `quarantine` ignore the
  wrong honest answer (the answered command is held, and quarantine does not change).

## Processor seconds and limits

- Level 1 is unchanged: the same plan, plugin v1 and reference logs; predicted processor seconds
  8.7..9.6 s (pt02) under the 40 s budget, R1 margin unchanged (>25 %).
- Level 2 reference: the same plan times, plus at most 16 rebuilds of 8 ms virtual sleep, mostly
  idle; predicted processor seconds 19..21 s (pt02 18.87..19.18 s), well under the 80 s budget.
- `always`: about 41 plugin runs each with 8 ms sleep (~0.33 s more virtual sleep), predicted
  processor seconds within 19..22 s; all timed checks keep their pt02 margins.
- R1 at the slowest honest job: limit 25 ms after the plugin's own sleep; predicted answer
  0.35 ms without rebuild and 8.35 ms with rebuild -> margin 1 - 8.35/25 = 0.66, at least 0.25
  for both reference (on rebuilds) and `always` (every job).
