# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed problem.md for the examples/checks. Only fusion.c is mine; control.c and health.c look done already. Wrote calibration + a 2-state Kalman filter with baro and rangefinder updates (source: problem.md "firmware/src/fusion.c" and fusion.h comments). Ignored range outside 50..4000, disabled baro after fault, ignore acc spike >25 m/s2.
Expect: host sample tests mostly green.

## Block 1, run 2 (~min 34)
Doing: sample tests all green, but twin host suite failed one check: high-altitude baro RMS 1.517 m. Found my baro_offset learning was accumulating (offset += 0.05*(alt-z)) instead of converging. Fixed to offset += 0.05*(alt - offset - z), and only learn after first range sample (range_recent_s starts at 1.0). Source: hint 5 + reading my own code.
Expect: high-altitude host check passes and flights actually run now.
Feeling: confidence 3/5, annoyed I burned a run on my own algebra typo but it was a fast catch. Next: see flight checks.

## Block 1, after run 2 (~min 38)
Result: all 16 checks green, 30/30 points, both flights pass. Host suite 50/50.
Feeling: relief 5/5. The filter was mostly fine; only the baro offset update was accumulating instead of subtracting itself. Still think the problem text is way too long for a firmware task, and I only understood half the "Words" glossary.
Next: done, go home.
BLOCK DONE