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

## H2: unacknowledged PICK copies drawn per station (written before any flight of the new draw)
Draw: for every station 0 to 3 copies of its PICK stay unacknowledged (S4: 1 to 3, the collided copy is one; S3 at
level 2: F7's 1 to 3, as before); with 3, no copy is acknowledged. At least one working station has 3 (without it no
run would see a fourth retransmission).
- l1/copies-by-station: about 0.2 % (1 of about 600 draws), 0 of 50. The fixed counts 4,x,y,z have to be the drawn ones.
- l2/copies-by-station and l2/level1-parser-copies: about 0.2 %, 0 of 50.
- l1/arm-no-retry: 0 of 50 (some station never gets an ACK; S4 always needs a second copy).
- references: pass every draw. No margin with a number moves (retransmit is a count); tdma start unchanged.

Measured, H2 (fly.py, 50 draws, ~/lab-scratch/qn15/fly-H2):
- l1/copies-by-station 0 of 50 (retransmit 50); l2/copies-by-station 0 of 50; l2/level1-parser-copies 0 of 50. Predicted 0.
- l1/arm-no-retry 0 of 50. Predicted 0.
- l1/reference 50 of 50, l2/reference 50 of 50. Predicted all.
