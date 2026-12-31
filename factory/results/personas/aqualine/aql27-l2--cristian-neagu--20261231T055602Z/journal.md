# Journal of Cristian Neagu

## Block 1 (~min 0-20, over pace)
Did: read problem.md and the two stub files, wrote mb_transact with 3 tries, busy retry and offline/online calls, wrote sched.c poll table with due_us grid and offline reschedule. Source: problem.md "The transaction" and "The schedule".
Tried to run host tests; typed 107 lines, allowance 100, had to revert sched_alarm_changed and the stagger offsets to get under. check passes everything except sched_alarm_changed (expected, I reverted it).
Felt: annoying that typing-left counts lines over the allowance; the check itself is fast which is nice. Confidence 3/5.
Next: put back sched_alarm_changed (small, force HMI due now), run check, then twin.
BLOCK DONE

## Block 2 (~min 38-58)
Did: put sched_alarm_changed back (force HMI due now), check all pass, ran twin.
Result: 47/47 PASS on first twin run. All 11 task checks green.
Felt: great, leaderboard points. The host check is super fast; the twin is a 3-minute wait, which is the main annoyance. Typing allowance counting lines over 100 forced me to drop code and retype it next block, that was silly. Confidence 5/5.
BLOCK DONE

