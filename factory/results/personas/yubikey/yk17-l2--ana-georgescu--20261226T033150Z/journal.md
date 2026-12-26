# Journal of Ana Georgescu

## Block 1, before run 1 (~min 4)
Done: read problem.md once in full. Starter is clear: single-slot last_nonce/last_challenge/last_seq with seq comparison, so new-seq replays slip through. Replaced with an 8-entry ring of {nonce, challenge}, count + next-insert index; auth_is_replay scans for pair match, then applies stale rule only when ring is full (nonce < lowest nonce in ring). Swapped handle_auth so touch is checked before replay (matches rule order 3 then 4). Removed old last_* state.
Note for mentors: ring wraps 0..7, 9th pair overwrites slot 0; replay_next advances modulo 8. seq is ignored entirely, as rules specify.
Expect: all 32 green first try.
Feeling: confidence 5/5. This is a straightforward 30-line fix; no Renode-specific surprises expected (I don't know Renode, only heard of it).
Next: run-twin.

## Block 1, run 1 (~min 20)
Result: 32/32 passed on the first run, build clean with -Wall -Wextra. Renode finished in ~5 s wall clock.
Mentor notes: (1) starter bug is pedagogical but plausible — comparing seq instead of pair identity is a classic mistake. (2) The stale rule assumes host nonces are monotonically increasing; real YubiKeys use per-boot counters/epoch, and a host that skips numbers would be refused; good discussion question. (3) Ring resets on power loss — documented as level 3. (4) Renode behaves like real hardware here from the firmware's point of view; no timing surprises. Students will struggle most with the check ordering (replay before touch) and with the "ring not full => no stale rule" boundary, plus forgetting that the 9th pair evicts the oldest.
Feeling: confidence 5/5, satisfied; scenario is realistic and clean.
Next: write feedback.