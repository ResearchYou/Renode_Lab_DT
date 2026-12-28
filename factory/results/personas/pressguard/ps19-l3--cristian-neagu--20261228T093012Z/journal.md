# Journal

## Block 1, run 1 (~min 0)
Skimmed problem.md and the headers. Copied the pattern into inputs.c (equivalent/antivalent pairs, 50 ms timers, latched faults, reset edge) and filled pg_scan() from the TODO comment.
Expect: native suite mostly green, maybe some scan ordering bugs.
Result: native 167/167, 15/17 checks pass. E3 and X1 fail with "ram was not closing" after an input fault / reset; probably my two-hand state stayed latched through LOCKOUT.
Feeling: confidence 4/5, annoyance 2/5. Almost all green on first shot, just these reset-chain failures.
Next: call pg_twohand_stop while LOCKOUT/SAFE too, rerun.

## Block 1, runs 2-4 (~min 24)
Tried stopping two-hand in LOCKOUT/SAFE and on ignored starts. Twin still fails E1-E3 and X1: after an input fault the next two-hand start did not close. Wrote a quick native test for the E2 stuck-NC sequence; discovered inputs.c was clearing cleared_closed when the repair sequence reopened the pair before RESET. Fixed it so once the pair has been seen open then valid closed, it stays qualified for the reset edge.
Result: sample check now passes reset recovery (IDLE, then CLOSING). No twin runs left this block.
Feeling: confidence 4/5, tired 3/5. Should be the last bug.
Next: run the twin in block 2.

## Block 2, run 5 (~min 24)
Ran the twin with the inputs.c clearing fix.
Result: 17/17 checks pass, 100/100 points. E1-E3 and X1 now go green; native suite 167/167.
Feeling: confidence 5/5, relief. The reset-edge clearing was the whole snag.
Next: done.

BLOCK DONE