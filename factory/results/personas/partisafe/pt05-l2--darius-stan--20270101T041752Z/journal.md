# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, looked at examples E1-E7. This is a lot of text but the table at line 93 is clear enough: answer OK/FAULT/TIMEOUT/REJECT/QUAR, release job answers OK.
Wrote ps_after_fault/ps_release to remember last faults and quarantine at 3 in 1000 ms (source: problem.md "The pure functions" and E6). Changed RESTART_MS to 100 so it is in 40..200.
In supervisor added release, quarantine, timeout 80 ms, and range reject (source: problem.md "The answers and limits on one page").
Expect: host tests maybe green, twin maybe some checks.
Result: check passed 37/37, host-tests green. Typing counted 35 lines (spent some fiddling to fit allowance, annoying).
Next: run the twin and see what checks are red.
Run 1: 36/39, only R1 red: after a fault job 4 answered 710 instead of 683. Aha, plugin v2 keeps curve table in scratch at offset 128 and a faulted run leaves half of it stale (source: plugin.c TABLE_OFF and README/statement "keeps a table ... from one run to the next"). Clear the table magic before each start so it rebuilds. Expect R1 green.
Run 2: 39/39 passed, all 18 checks green! honest fixed. Feeling: confidence 5/5, relieved, that table thing was sneaky. Next: nothing, done.
BLOCK DONE

