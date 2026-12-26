# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 4)
Read main.c first, then skimmed problem.md. Starter only remembers one request and compares seq. Replaced it with a ring of 8 entries (nonce + challenge), head/count, pair lookup, then stale rule when full (nonce < min of ring). Swapped AUTH check order so touch comes before replay. Kept a replay_entry_t struct. Expect all 31 checks green on first run; if not, probably the stale boundary.
Feeling: confidence 4/5, frustration 1/5.

## Block 1, after run 1 (~min 8)
Result: 32/32, all checks green on the first run. No compiler warnings. The ring of 8 plus the stale rule (only when full, strictly less than min nonce) and touch-before-replay order matched every case, including RING_FORGETS_NINTH and STALE_BOUNDARY.
Feeling: confidence 5/5, frustration 1/5. Done way faster than expected; Zephyr/Renode wasn't even needed, this was plain bare-metal C, same mental model as STM32 register poking. The `run-twin` black box and the no-shell workspace feel odd for an embedded IDE, but it worked.
Next: write feedback and wrap up.

BLOCK DONE

