# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom once. It says the starter remembers only one request and compares the sequence number too, and the ring should keep the last 8 (nonce, challenge) pairs. Also the check order must be touch before replay (source: problem.md "Rules").
Ran the starter as-is. Got 26/32: the failures are REPLAY_NEXT_SEQ, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ, REPLAY_STALE, REPLAY_IN_WINDOW, RING_HOLDS_EIGHT. That matches what the statement says.
Feeling: confidence 3/5, a bit nervous about the stale rule wording.

## Block 1, change 1 (~min 5)
Doing: replaced last_nonce/last_challenge/last_seq/have_last_auth with arrays of 8 nonces and 8 challenges (ring_nonce, ring_challenge, ring_count, ring_next). In auth_is_replay: if the ring is full and req->nonce is lower than every ring nonce, return 1 (stale rule); otherwise loop over ring and return 1 if nonce matches and same_challenge matches. In auth_remember: write into ring_next, advance modulo 8, increment ring_count up to 8. In handle_auth swapped order so !touch is checked first, then auth_is_replay.
Expect: all 32 checks green. I checked the worked example logic on paper: a known nonce with a new challenge is not a match, and sequence number is ignored.
Feeling: confidence 3/5. Next: run-twin.

## Block 1, run 2 result (~min 24)
Result: 32/32 PASS, all 6 previously failing checks fixed, none broken (seed 4009152155). The stale rule worked as I read it: only when the ring has exactly 8 pairs and the nonce is lower than every nonce in the ring. RING_FORGETS_NINTH passed because that nonce wasn't the lowest. The check order change also fixed REPLAY_NO_TOUCH staying ERR_TOUCH.
Feeling: confidence 5/5, relieved it worked first try. I understand the discussion questions better now: reset clears the ring, stale rule catches only below the minimum nonce, and request 29 would need the host to remember more history or guarantee nonces don't go backward.
Next: done, write feedback.

BLOCK DONE