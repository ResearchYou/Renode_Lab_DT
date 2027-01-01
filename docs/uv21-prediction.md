# uv21: prediction, written before the images are built

**The fault.** R10 says the offsets "make this so when every controller keeps R9", and R9 allows
5 ms either way. The check asked that MAIN green be lit at the very instant the platoon arrives,
with only the 2 ms lead of the offsets to spare: a firmware 2.3 ms late at one controller kept R9
and failed `green-wave`, worth 4 of 34 points. In the level 2 sessions of uv15 to uv20, 17 runs
of 10 sessions report a late band; in seven of the runs it was the only check that failed.
The margins table did not show it, because it measured the band's width only.

**A second one of the same kind.** R4 says "at least 1000 ms" and the check compared with 1000.0: a green cut at exactly
1000 ms by a controller whose crystal is 300 ppm fast lasts 999.7 ms on the bench's clock, less the loop's millisecond.
Two of the six level 3 sessions of uv20 lost a run to it (999.3 and 999.6 ms, the only failed check). uv17 had allowed 5 ms
at the ranges of R1 and R14 for this reason and left R4 out. It has them now; `ranges_low` of levels 2 and 3 cuts at 1000 ms.

**The change.** The band may begin up to 8 ms after the platoon (twice R9's 5 ms, less the lead).
The width stays at 75 % of MAIN green. No statement changes: its sentence is now true.

| row | level | result |
|---|---|---|
| `grid_edge` (new: controller 0 is 3 ms early, the others 3 ms late) | 2, 3 | passes at both seeds; band 3 to 6 ms after the platoon |
| `ranges_low`, now with greens cut at 1000 ms | 2, 3 | passes at both seeds |
| `slew_too_fast` | 2 | as before without `green-wave` at seed 2 (6.5 ms late there); two other grid checks still fail it |
| every other row of uv20 | 1, 2, 3 | the same failing checks |
| reference, 20 seeds a level | 2, 3 | band begins 1 to 3 ms before the platoon |

The last three lines come from judging the kept logs of uv20's matrix (78 runs of levels 2 and 3)
with the old and the new check: one verdict changes, `slew_too_fast` at seed 2.
