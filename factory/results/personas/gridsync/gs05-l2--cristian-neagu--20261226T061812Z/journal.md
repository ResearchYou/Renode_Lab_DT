# Journal of Cristian Neagu

## Block 1, before run 1 (~min 8)
Skimmed the problem and the TODOs. Copied the pattern: compare fields in order for BMCA, table of 12 with 2 s timeout, filter keeps last 8 samples and takes min of each direction minus asymmetry, holdover returns integral, lost quality returns HOLDOVER if locked. Expect build maybe OK, native tests maybe pass; report will show what's next.
Result run 1: build and host tests green, 13/15 checks, but LOCKED late (20.71 s) and pmu2 LOCKED only 90.9 %. The min-per-direction filter lags the moving offset. Switching to reject exchanges whose round trip is >5 us above the minimum, and use the current clean sample's offset. Expect lock before 15 s and honest-quality green.
Result run 2: all 15 checks green, 31/31. Lock at 6.05 s, plenty of margin on accuracy and holdover. Feeling: great, quick win, the loop is fast enough. Next: done.

BLOCK DONE

