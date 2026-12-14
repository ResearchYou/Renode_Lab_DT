# Lab journal – Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom once. My lab partner is sick, so I'm alone today.
Task: implement `auth_is_replay` and `auth_remember` in firmware/main.c only.
The starter only remembers ONE last request and also compares seq, that's why 5 replay
checks fail. The identity is (nonce, challenge) - not seq (source: problem.md "Replay rules").
Need: a ring of 8 accepted pairs, reject if pair is in ring, plus a stale rule
(nonce lower than the lowest nonce in the ring once it is full).

## Block 1, run 1 (~min 6)
Did: nothing yet, just ran the starter once to see the report.
Expect: lots of FAIL on the replay checks.
Result: 5 FAILs, exactly the replay ones. Functional side is fine.
Feeling: confidence 2/5, frustration 1/5. At least I know what breaks.
Next: replace last_* vars with a ring of 8 (nonce + challenge per slot).

## Block 1, run 2 (~min 18)
Did: removed last_seq and the single-request storage, added ring_nonce[8],
ring_challenge[8][32], ring_count, ring_next. auth_is_replay loops over the ring
comparing nonce AND challenge, then applies the stale rule (lowest nonce in ring).
auth_remember writes into ring_next and wraps with % TOKEN_REPLAY_WINDOW.
Expect: the replay checks go green, counters stay put on replays.
Feeling: confidence 3/5, frustration 2/5. I hope % on the index is right for a ring.
Next: run.

### Run 2 attempt 1 – refused
"twin could not start (platform problem, not your code)", exit 2, not counted. The build
step was fine before; this looks like the lab machine, not me. Trying once more.

## Block 1, run 2 result (~min 21)
Result: ALL 21 checks pass, replay 6/6. Table shows every replay as ERR_REPLAY, counter
unchanged, MAC all zeros. The honest fresh AUTH still counts (11).
Feeling: confidence 5/5, frustration 1/5. Honestly surprised it worked first time after the
refused run; I re-read the loop to make sure ring_count is what it is (0 at boot, so the
stale rule can't fire before the ring fills).
Next: write the discussion answers for the exam.

## Discussion questions (my answers, for studying)
1. A reset forgets the ring (RAM only), so every pair is forgotten and any old captured
   AUTH would be accepted again once the ring is empty - at most the 8 most recent ones
   would even be reachable that way.
2. A real token keeps the counter in flash so a reset (or a power cut) cannot rewind it.
   Otherwise replaying the old pairs works after reset.
3. Window alone: it only covers 8 pairs, anything older falls out and is accepted (the
   stale test). Stale rule alone: it only looks at nonces below the lowest one, so a replay
   of a recent but still-in-window pair (REPLAY_IN_WINDOW, 0x104) would get through.

BLOCK DONE