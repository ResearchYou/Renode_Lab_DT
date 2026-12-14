# Journal - Darius

## Block 1, start (~min 0)
Skimmed problem.md for the examples. Basically: start code checks replay wrong (only last request, compares seq, which shouldn't matter), and touch comes before replay. Need a ring of 8 pairs (nonce + challenge) and a "stale" rule when the ring is full. ok, it's just arrays and indexes, like a sliding window problem. Let me write it.

## Block 1, run 1 (~min 12)
Doing: swapped the one-request check for a ring of 8 (nonce, challenge) pairs + a stale rule when it's full, plus replay before touch (source: problem.md "Replay rules" + the Ring/Worked example section). Deleted the old statics.
Expect: replays go red... green I mean, the replay rows pass, everything else untouched.

## Block 1, run 1 result (~min 18)
Result: everything passed except REPLAY_NO_TOUCH, it wanted ERR_TOUCH and I gave ERR_REPLAY. So the precedence is literal, touch before replay.
Feeling: confidence 4/5, frustration 2/5. Annoying but easy fix, just swap the two branches.

## Block 1, run 2 (~min 25)
Doing: swapped the if/else so no-touch wins over replay (source: the failed check + the precedence line in problem.md).
Expect: the one red row goes green, everything else unchanged.
Result: ALL PASSED, 27/27 (16 functional, 6 replay, 2 precedence).
Feeling: confidence 5/5, frustration 1/5. Done in two submits, like an easy task on the judge. The ring plus the stale rule were the only real idea, the rest was just reading the precedence line.
Next: nothing, submit.

Solution: ring of 8 (nonce, challenge) pairs, stale rule when it is full, touch checked before replay, seq never compared.

BLOCK DONE