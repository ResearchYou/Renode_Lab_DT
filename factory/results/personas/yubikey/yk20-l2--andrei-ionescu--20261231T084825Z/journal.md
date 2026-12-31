# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read main.c first, then skimmed problem.md. Starter has a single-pair replay memory with seq compare. Problem says: 8-entry ring of (nonce, challenge), ignore seq, stale rule when ring full (nonce < min in ring), and touch must be checked BEFORE replay. Implemented ring with count/head, stale check only when ring_count == 8, touch-first order in handle_auth. First run.

## Block 1, run 1 (~min 5)
Expect: all 31 request checks green (starter was 26/32).
Result: 32/32 on the first run. All checks green including REPLAY_STALE, RING_HOLDS_EIGHT, RING_FORGETS_NINTH, REPLAY_NO_TOUCH. ~5s simulated, no warnings from the GCC build.
Feeling: confidence 5/5, frustration 1/5. Straightforward once you read the rules carefully. The stale rule and the ring order were the only subtle bits (checking stale only when the window is full, and touch before replay). Renode/run-twin felt like a normal build-and-run button, nothing to complain about.
Next: nothing to fix. Session done.

BLOCK DONE