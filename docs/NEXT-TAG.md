# For the next image

Everything here changes the image, so it waits for the next one. `cs20` is the image of record.

1. labkit 1.16.0 (`cs20` is on 1.14.0). `labkit.results.build_errors` shows up to five compiler errors;
   `trusted/tools/grade.py` takes the first line only. The sentence of a run stopped by its budget names
   both causes.
2. The level 2 budget, 480 s, is now 2.9 times the dearest accepted design: `alt2_tc_window@s2` took
   167.4 s in the `cs20` matrix, where the dearest of `cs19` had taken 157.9 s. Three times is 510 s. The
   late rows then stop later: `loop_late` stopped at 74 % of the plan, 85 % is the limit.
3. The level 1 reference was flown at seeds 1 and 2 only; four draws are wanted at each level.
4. Printed-plan programs in pairs (rule 10d of `SCENARIO_CONTRACT.md`): `claims_hk` and `claims_live` know
   nothing of the plan. Wanted is a program without one lesson, and the same program with what the prints
   of the two seeds give away.
