# Journal of Andrei Ionescu

## Block 1 (~min 0-21)
Doing: read the starter first, then the problem statement (source: problem.md "The rules" and "Where to start"). Wrote the level 2 logic in one go: split raw track-circuit mask from 1 s debounced mask, per-section release (source: problem.md R6), cancel always accepted with 8 s lock if approach occupied else immediate release (source: problem.md R7), timeout 6.05 s and point drive off on detection/cancel.
Expect: host tests still pass; first twin run green on most checks.
Feeling: confidence 4/5, frustration 2/5. The Zephyr devicetree/Kconfig stuff did not even show up, mostly plain C, but all these hidden timing rules are annoying; why not just give a proper testbench.
Next: run the twin and see what actually breaks.

## Block 2, run 1 (~min 23)
Doing: nothing changed, first twin run of the level 2 code.
Expect: most checks green, maybe one timing edge.
Result: 30/30, 13/13 checks pass on the first run. Pure functions 1377/1377. No accidents, cancel and release green.
Feeling: confidence 5/5, frustration 1/5. First try full score, honestly the problem statement gave away the design in "Where to start" and the timing windows are generous. Still think the Zephyr side is overkill for a state machine and the tooling feels like a student lab, not industry.
Next: done, collect feedback.
BLOCK DONE

