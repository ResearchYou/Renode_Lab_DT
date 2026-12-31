# Journal of Darius Stan

## Block 1 (~min 0-39)
Skimmed problem.md for the examples and the "where to start" list. Wrote the fault history in ps_pure.c (last 3 times, quarantine if third within 1000 ms, wait 100 ms, release clears it). In supervisor.c: release job answers OK and clears; quarantined jobs answer QUAR without running; 70 ms timeout via k_sem_take and answer TIMEOUT with same backoff; reject cmd outside 0..1000. Kept the abort-before-read so toctou value cannot change after check.
Expect: host-tests and build green, then maybe deadline/range/copy/object/quarantine/once.
Feeling: confidence 3/5, tired already. 39 typed lines, this block cost 39 min.
Next: run-twin and read verdict like a judge.

## Block 1, run 1 (~min 39)
Result: 39/39, all 18 checks green first try. Build and 150/150 host tests passed.
Feeling: confidence 5/5, shocked. Honestly just followed the "where to start" list and the examples; the twin gave the verdict fast, cool sim tho.
Next: done.

BLOCK DONE