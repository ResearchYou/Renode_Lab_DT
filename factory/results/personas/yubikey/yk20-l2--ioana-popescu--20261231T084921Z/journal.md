# Journal of Ioana Popescu

## Block 1, run 1 (~min 3)
Doing: read problem.md and main.c. The starter only stores one last_nonce/last_challenge/last_seq and checks seq too. I need an array of 8 (nonce, challenge) pairs, a replay check with a stale rule, and swap the touch/replay check order. First I'll run the starter as the problem says, to see the 26/32.
Expect: 26 pass, 6 fail.
Result: 26/32, exactly the 6 replay checks fail (REPLAY_NEXT_SEQ, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ, REPLAY_STALE, REPLAY_IN_WINDOW, RING_HOLDS_EIGHT). Starter really only checks seq too.
Feeling: confidence 3/5, frustration 1/5. The rules table is clear enough.

## Block 1, run 2 (~min 12)
Doing: replaced last_* with ring_nonce[8], ring_challenge[8][32], ring_count and ring_next. auth_is_replay checks pair in ring first, then stale rule only when ring full (nonce below lowest). auth_remember writes at ring_next and wraps. Swapped handle_auth so !touch is checked before auth_is_replay.
Expect: all 32 green, including REPLAY_NO_TOUCH (ERR_TOUCH) and RING_FORGETS_NINTH (OK).
Result: 32/32 green! All 6 failed checks fixed, none of the other 26 broke. RING_FORGETS_NINTH passed as OK because its nonce is not below the lowest in the ring.
Feeling: confidence 5/5, relief. It worked on the first try once I understood the ring and stale rule.
Next: none, token passes.

BLOCK DONE