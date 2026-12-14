# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 8)
Started with the starter code like always, then skimmed problem.md. The task is only
`auth_is_replay` / `auth_remember` in main.c: keep the last 8 accepted (nonce, challenge)
pairs in a ring, a pair in the ring = replay, and once the ring is full a lower nonce than
the lowest remembered one = replay too. Sequence number is not part of the identity
(source: problem.md "Replay rules"). Precedence CRC > cmd > touch > replay, so the touch
check has to move above the replay check in `handle_auth` (source: problem.md, same
section). Rejected requests must not touch counter or ring.
Plan: plain struct ring, insert only on accepted AUTH, stale rule only when count ==
TOKEN_REPLAY_WINDOW, lowest nonce tracked by scanning the ring (8 entries, no need for
anything smarter). Also drop the old single-last statics. Writing it in one go.
Feeling: confidence 4/5, frustration 1/5. Renode and this makefile are new to me but the C
is trivial.

## Block 1, before run 1 (~min 20)
Done: replaced the single-last statics with an 8-entry ring of (nonce, challenge),
`auth_is_replay` checks pair match then the stale rule (only when full), `auth_remember`
inserts on accept only. Precedence comment fixed (replay before touch was already the
order in `handle_auth`). `token_response_init` already zeroes the MAC on errors.
Expect: the replay rows go ERR_REPLAY, `LOW_NONCE_NOT_FULL` and `STALE_BOUNDARY` accepted,
MACs match on OK rows. Recipe check: `STALE_BOUNDARY` is a nonce equal to the lowest, and
the rule is strictly lower -> fresh. `REPLAY_STALE` is below the lowest -> replay.
Feeling: confidence 4/5, frustration 1/5. Main worry is the toolchain, not the logic.

## Block 1, after run 1 (~min 24)
Result: 26/27, only `REPLAY_NO_TOUCH` red — it wants `ERR_TOUCH`, I answered `ERR_REPLAY`.
So the order is CRC > cmd > touch > replay, touch before replay (source: run 1 check
output + problem.md "Precedence"). Moved the touch check above the replay check in
`handle_auth`. Everything else is green: ring, stale rule, boundary, MACs.
Feeling: confidence 5/5, frustration 2/5. Annoying, I read the precedence line backwards.
Next: rerun to confirm nothing else moved.

## Block 1, after run 2 (~min 30)
Result: ALL TOKEN SECURITY CHECKS PASSED, 27/27, `REPLAY_NO_TOUCH` now `ERR_TOUCH`, no
regressions, counter and ring untouched on errors. Two runs total, no hint needed.
Feeling: confidence 5/5, frustration 1/5. Good enough for a Saturday; only the precedence
line cost me a run.
Take for the team lead: the ring + stale rule is easy C, the real work in a product would be
keeping the counter in flash and something stronger than this toy keyed mix.
BLOCK DONE