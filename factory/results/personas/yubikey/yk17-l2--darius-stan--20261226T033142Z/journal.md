# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md looking for examples. It's C firmware for a security token. Task says write auth_is_replay and auth_remember, keep last 8 (nonce, challenge) pairs, and fix order of checks in handle_auth. Saw worked example: ring of 8 pairs; if full and nonce lower than all 8 -> replay. Compiler is the judge, let me just run first to see the verdict like Codeforces.
Feeling: tired, confidence 2/5. C looks weird with the static and pointers but the logic is simple.

Next: run untouched to see baseline.

## Block 1, run 1 (~min 4)
Result: 26/32. Same as problem says. The 6 fails are replays and stale. Also REPLAY_NO_TOUCH passed for wrong reason.
Doing: replaced last_* with ring arrays of size 8, FIFO using ring_next. auth_is_replay checks stale (full ring and nonce < min) then pair match (nonce + same_challenge). auth_remember stores at ring_next. Swapped order in handle_auth: touch check first, then replay. (source: problem.md "Rules" and worked example)
Expect: all 32 green.
Feeling: confidence 4/5, this is just a queue + set, easy logic. C syntax was mostly copy-paste from starter.
Next: run-twin.

## Block 1, run 2 (~min 8)
Result: 32/32, all checks green, 6 fixed 0 broken. First try. Sim was cool, took a few seconds.
Feeling: confidence 5/5, surprised C compiled first time. Problem text was a bit long, examples with the table were what I actually used.
Next: done, write feedback.

BLOCK DONE