# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read the problem and starter. Pure functions look already right (table/odd routes). Level 2 TODO is in raillock.c: 1 s free rule, section-by-section release, cancel with 8 s lock, cancelled state. Wrote all four in one pass by pattern-matching the starter. Expect release/debounce/lock/cancel to turn green; not sure about edge cases.
Feeling: confidence 3/5, tired but rushing for the leaderboard.

## Block 1, run 1 (~min 3)
Result: build failed, typo last_of(r) instead of last_of[r].
Fix: bracket typo, rerun.

## Block 1, run 2 (~min 6)
Result: same typo on another last_of(r) line. Fixed both, rerun.

## Block 1, run 3 (~min 9)
Result: third last_of(r). Fixed it and grepped, no more. Tired, should have searched all at once. Rerun.

## Block 1, run 4 (~min 12)
Result: 30/30, all checks green. The level 2 changes (1 s free rule, section release, cancel lock) all passed on the first real run. Loop was fast, only my typos wasted two builds.
Feeling: confidence 5/5, happy, would complain that one build error should list all occurrences.
BLOCK DONE

