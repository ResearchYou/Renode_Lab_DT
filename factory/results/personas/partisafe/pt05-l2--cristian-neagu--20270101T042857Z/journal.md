# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read the problem and the two starter files. Copied the level-1 shape and filled in the `TODO(level 2)` spots: fault history in `ps_after_fault`/`ps_release`, plus release/quarantine/timeout/reject in the supervisor. Used a 70 ms deadline and 50 ms back-off. Host check green, 37/37.

## Block 1, run 1 (~min 5)
Result: 36/39, only `honest` red: job 4 after a `wr_stack` fault answered 439 instead of 388. All the other run checks green.
Looking at the bench log: job 3 faulted right after the plugin refreshed half its curve table in scratch, so job 4 computed from a mixed table. The problem says a run that builds the table first is 8 ms slower and still fits R1. So I'll zero the table's magic word in scratch before each run (source: problem.md "ps_scratch ... version 2 keeps a table").
Expect: plugin rebuilds the table each run, 388 for job 4, honest goes green.
Feeling: confidence 4/5, frustration 1/5. Good first pass, mainly annoying that one scratch leftover breaks the next honest job.
Next: run-twin.

## Block 1, run 2 (~min 10)
Result: 39/39, all 18 checks green. `honest` passed with exact curves after faults and timeouts. Ran out of patience only for the extra scratch-table gamble, but the rebuild note in problem.md paid off.
Feeling: confidence 5/5, frustration 1/5. Done in two runs; loop was fast enough for a 2 a.m. hackathon.
Next: none, session passed.

BLOCK DONE