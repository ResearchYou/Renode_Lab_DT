# Journal of Andrei Ionescu

## Block 1, run 1 (~min 5)
Skipped straight through the starter: the pure functions in mp_pure.c look done, only medpanel.c has TODO(level 2). Ran the starter once to see the baseline: 14/36, all the level 2 checks red (source: run-twin output).
Wrote the whole level 2 state in one go: per-condition active/latch bits, 100 ms trip and clear timers with the clear thresholds from problem.md "The conditions", silence deadline 2.0 s, buzzer half-period toggling per priority (100/250/500 ms), lamp on annunciated. I put the clear thresholds in a local table because mp_pure.c only has the trip table.
Expect: most of the level 2 checks green, maybe some edge timing issue.
Feeling: confidence 4/5, frustration 1/5. Zephyr is fine once you just poll the provided API; no HAL surprises here.
Next: run-twin and read the first failing check.

## Block 1, run 2 (~min 8)
Result: 36/36, all 17 checks green on the first level-2 run. Fixed 9 checks at once.
Feeling: confidence 5/5, frustration 0/5. Bare-metal polling, timers and a buzzer half-period — straightforward. The only time I spent was skimming the Zephyr-specific harness, which is small.
Notes: 110 typed lines cost me ~31 min of block time; no surprise, I wrote the whole thing in one go.
BLOCK DONE

