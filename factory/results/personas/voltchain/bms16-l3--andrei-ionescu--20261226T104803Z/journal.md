# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, bms.c, proto.c, headers), then skimmed problem.md.
So this is a Zephyr thing, 10 ms tick, 100 ms measurement slot. Most of chain.c and proto.c
was already filled in; my TODOs are the level-3 ones: ping localize, measure, slot, control,
send_balance, and balance_update. Filled them in on the first pass: SNAPSHOT + 1 retry
READ_ALL, PING 1..4 with hop counter, limits held on one missed round then zero, protect with
the 120 ms safe-current wait, balance masks re-sent every 1 s with duration 10. Set the
initial limits to 0/0 until the first valid round. No host tests available in this view, so
straight to run-twin.
Expect: build goes through, maybe a few scenario checks red on timing/first round.
Result: run-twin passed 16/18 checks, score 31/34. SoC, limits table, F4, F6, F7 all green first try.
F9 failed: stale seq did not produce a 0/0 LIMITS frame. Looking at the timestamps, control
zeroed the limits but only the 10 ms tick sends LIMITS every 100 ms; the next fresh round
restored the limits before the next LIMITS tick fired. Fix: call bms_limits_send from
bms_control too. Balancing failed only because I reverted TODO 8 to stay within the block's
typing allowance; I will put it back next block.
Feeling: confidence 4/5, annoyance 2/5 (the IDE refused my whole edit because of the line
count; in Keil I just type).
Next: send LIMITS from control, restore balance_update and bms_send_balance.

BLOCK DONE

## Block 2, run 2 (~min 29)
Doing: added bms_limits_send in bms_control so a stale round sends 0/0 immediately, and
restored the balancing selection + SET_BALANCE sender (duration 10, re-sent each 1 s).
Expect: F9 limits go to 0/0 on the stale round, balancing bleeds cell 13 in the rest window.
Feeling: confidence 4/5, mildly annoyed the first run wasted a run on a one-line omission.
Result: 18/18 checks passed, 34/34 points. F9 zeroed limits at 19.032 s and recovered at
19.125 s; balancing had 44 decisions checked and bled cell 13 for 3.00 s of the rest window.
Feeling: satisfied, 5/5 confidence. Still think the tooling (no shell, no host tests in the
workspace view, typing quota on edits) is clunky compared with Keil/git, but the report is clear.
Next: done unless the harness asks for feedback.json.

BLOCK DONE