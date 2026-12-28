# Journal of Cristian Neagu

## Block 1, run 1 (~min 5)
Doing: skimmed problem.md once, filled the three TODO(level 3) spots in gw_uds.c: tick (2 s lockout clear, 5 s session timeout), 27 01/02 seedkey with wrong-key count + 2 s delay, 2E D010 write with the checks in the listed order (source: problem.md "Level 3").
Expect: build ok, maybe a red native-test on edge cases.
Result: build green, host tests 251/253. Only 2E D010 returns nothing — I cut the positive response lines to fit the 100-line block limit and forgot to put them back before running. Annoying. Everything else (27 security, lockout, S3) passed.
Feeling: confidence 4/5, frustration 2/5. Easy fix next block.
Next: write the 6E D0 10 response, rerun.
BLOCK DONE

## Block 2, run 2 (~min 42)
Doing: put back the four lines of the positive 2E D010 answer: `6E D0 10`, len 3.
Expect: all host tests green, then the shift checks run.
Result: 253/253 host tests and all 15 checks green, 26/26 points. Done in two runs, no hints.
Feeling: confidence 5/5, frustration 1/5. The only speed bump was the block line cap making me cut lines and then forgetting them; the run/report loop itself was fast.
Next: write feedback and get some pizza.
BLOCK DONE