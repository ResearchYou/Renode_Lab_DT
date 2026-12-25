# qn15 predictions, written before the flights of each hole. Never edited afterwards; measured numbers are added beside.

## H1: drift drawn per run (written 25 December, 22:2x, before any flight of the new draw)
Draw: every station's crystal drift is an integer in [-550, +550] ppm, at least one station at +350 ppm or more.
- l1/drift-table, l2/drift-table: pass about 0.5 % of draws (0 or 1 of 50, about 2 of 306). Why: the table passes only
  if all six stations (the dead one sends HEARTBEATs too) lie within about 250 ppm of its entry (2 ms over the 8 s
  gap); each entry covers 36 to 45 % of the range.
  A table chosen to be the best one (every entry +300 ppm) would pass about 1.2 % (computed, not flown).
- l1/arm-no-drift: 0 of 50 (at least one station is always 350 ppm fast: 2.8 ms early, before its slot).
- references: pass every draw. pick margin stays about 25 % (draw_run.py refuses an event where the specified detector
  is off by more than 75 ms, drift included); sync worst stays about 0.35 ms of 2 (the regression takes a linear drift
  out whatever its size); TDMA start unchanged, 3.44 ms of 5.4.

Measured, H1 (fly.py, 50 draws, seeds 10001..10050, ~/lab-scratch/qn15/fly-H1):
- l1/drift-table 0 of 50 (sync-accuracy 50, tdma-discipline 49); l2/drift-table 0 of 50 (sync 50, tdma 48). Predicted 0.5 %.
- l1/arm-no-drift 0 of 50. Predicted 0.
- l1/reference 50 of 50, l2/reference 50 of 50. Predicted all.
