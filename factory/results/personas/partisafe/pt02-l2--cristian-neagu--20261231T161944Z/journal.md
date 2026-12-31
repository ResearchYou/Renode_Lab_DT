# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the problem and the TODOs. Pure functions first: ps_after_fault keeps last 3 fault times, quarantines at 3 within 1000 ms, otherwise returns 100 ms backoff. Supervisor: release job clears quarantine and answers OK; quarantined jobs answer QUAR; a take timeout of 70 ms answers TIMEOUT and counts as a fault; out-of-range results answer REJECT without touching valve.
Expect: host tests green, most checks green.

## Block 1, run 1 (~min 5)
Result: 39/39, 18/18 checks passed on the first run. Pure functions 141/141. Done, quick win.
Feeling: confidence 5/5, frustration 1/5. Nice, no debugging loop needed.
Next: nothing, grabbing pizza.
BLOCK DONE