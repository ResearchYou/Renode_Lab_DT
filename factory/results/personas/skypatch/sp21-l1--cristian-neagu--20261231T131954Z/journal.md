# Journal of Cristian Neagu

## Block 1, run 1 (~min 25)
Doing: filled in all four TODOs (offer/refuse, erase and journal progress, DATA write + record progress, verify and record trial before RESULT 0, retry GET, reset 50 ms after RESULT).
Expect: mostly green, maybe tricky cut/duplicate cases.
Result: 13/14 checks, 19/22 points. Only failure: station B (id 3) refused the genuine v2 with code 3.
Feeling: confidence 4/5, annoyance 3/5. Almost everything passed on the first run, but that code 3 is confusing.
Next: looked at n2/n3 logs: while the crashing v2 is on trial in slot A, the journal still has active=B (old slot) and pending=A, so my "other slot" came from active_slot and I called the genuine offer for slot B wrong. Rule 1 says when trial=1 the running slot is pending_slot. Use pending_slot as running slot while trial is active, then stay still during trial without answering 3 for the good slot.
## Block 2, run 2 (~min 25)
Doing: used pending_slot as running slot when trial is active, so offers for the good-slot backup aren't called code 3 (source: rule 1 / n2-n3 logs).
Expect: all-updated goes green, rest should stay green.
Result: 14/14 checks, 22/22 points, verdict pass. Fixed all-updated.
Feeling: confidence 5/5, satisfaction 5/5. Fast green loop, done in two runs.
Next: write feedback.
BLOCK DONE

