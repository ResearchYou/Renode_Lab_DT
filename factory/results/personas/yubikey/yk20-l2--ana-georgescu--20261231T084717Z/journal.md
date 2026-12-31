# Journal of Ana Georgescu

## Block 1, before run 1 (~min 8)
Read problem.md once, then main.c and token_protocol.h. The task is small: ring of 8 (nonce, challenge) pairs with write index and count; replay if pair is in the ring, or ring full and nonce < every stored nonce. Move touch check before replay check in handle_auth. Removed last_nonce/last_challenge/last_seq/have_last_auth.
Expect: all 32 checks green on the first try (reference is ~30 lines and the spec is explicit).
Notes for mentors: this is a textbook replay-window exercise, but the stale rule with an unsorted 8-entry ring is O(8) per request — fine on an F4, though on a real product I'd expect a monotonic counter persisted in flash/RTC and at least `volatile` or a mutex around the ring if this were called from an ISR. Here everything is polled in main(), single-threaded, so no race. Another realism gap: the frame has no length field and no separate AUTH touch flag in the request — the touch comes from MOCK_STATUS, which is a mock convenience, not HID.

## Block 1, after run 1 (~min 11)
Result: 32/32, all green, passed on the first run. Compiler clean with -Wall -Wextra.
Feeling: satisfied, 5/5 confidence. This was quick — maybe 15 minutes including reading, well inside the block.
Realism verdict: the protocol/CRC/frame plumbing is fine and the replay rules are clearly specified and well tested (the stale boundary and the ring-forgets-ninth cases are nice). What mentors must explain to students:
- The difference between "in the ring" and "older than everything in the ring": the stale rule only applies once the ring is full. LOW_NONCE_SEVEN_PAIRS and STALE_BOUNDARY are the two cases students will trip on.
- Touch is checked before replay, so a replayed AUTH without touch returns ERR_TOUCH, not ERR_REPLAY (request 9). The starter masks this bug.
- When the ring is full, the 9th pair evicts the oldest; the stale rule catches a replayed pair below the minimum nonce, but a nonce inside the window whose pair was evicted (request 29) is accepted — inherent to an 8-slot window without a persistent monotonic counter.
What students will struggle with: C pitfalls around the ring index/count (off-by-one before full, wraparound), comparing the 32-byte challenge with memcmp vs a packed struct, and not forgetting to clear the ring state. The problem statement gives the worked example, which should cover most of it.
Hardware/realism notes: on a real token the replay state would need to survive reset (level 3) and the counter/MAC state would live in a secure element; the mock's direct MOCK_STATUS touch bit and word-wise register transport are clearly emulator glue. The 10 ms per-answer budget is generous enough for any sane loop; no busy-wait or timing traps here.
Next: done, no hints needed.
BLOCK DONE