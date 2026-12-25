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

## H3 (written before any flight on the new draw, 2026-12-25)
Change: level 2 only (level 1 has no Pd): the 1/2/3 Hz shares of every station's P drawn from the event seed
(w1 uniform 0..0.4, w3 uniform 0..1-w1, w2 the rest), and a run is taken only if Pd/peak of its working
stations differs by a factor >= 2.7 between largest and smallest (2.7 > 1.5^2 = 2.25).
- l2/pd-from-peak: expected share 0 % (0 of 50): no constant is within 1.5 of both ends of a factor 2.7;
  noise in a participant's peak could at most rescue a run near the limit (< 1 %).
- l2/reference: passes 50 of 50. Pd margin moves from 0.469 (worst |ln| 0.215 of 0.405) down to about 0.3
  (worst |ln| about 0.28): a 1 Hz-rich P loses up to 20 % at the 0.8 Hz corner; the draw rule caps it at 0.304.
  Pick margin about 0.27 to 0.30 (less acceleration in a low-frequency P, same 75 ms draw rule).
  Peak margin unchanged (about 0.8).
- Pd per 0.1 mg of peak: about 3 to 12 um (was 5.4 to 7.9).
Measured H3 (fly-H3b, 50 draws): l2/reference 50/50, l2/pd-from-peak 0/50 (pd-accuracy 50). Before: 50/50 pd-from-peak.
Differences from the prediction's design (made before the flights, after the first design gave no usable event
in 20000 candidates): shares are w1 0..0.55 (arcsine), w2 0..0.2, w3 the rest, spread rule 2.4, the P's
band-passed strength held at level 1's, and a rule that 0.7 and 1.0 Hz corners pass every station.
Pd per 0.1 mg: 2.6 to 10.9 um (50 draws, tests/margins/sweep_l2.py's stations()).
Found after H3 was pushed (simulation, before any cluster row): the mutant peak-from-trigger passed
2 of 8 draws (seeds 3 and 5): with drawn shares the late window often holds the P's largest value too.
draw_run.py now takes a run only if at one station the late window is off by a quarter. 8 of 8 fail.
