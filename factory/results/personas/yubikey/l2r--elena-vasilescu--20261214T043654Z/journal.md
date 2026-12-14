# Journal of Elena Vasilescu

## Block 1, before first run (~min 0-8)
Read problem.md tables and the request/response layouts first, as always. The
frame is like a Modbus RTU frame in spirit: fixed length 64, magic `59 4B`,
version, seq (transport only!), cmd, nonce 6..9 LE, challenge 10..41, CRC-8
(poly 0x07, seed 0) over 0..61, guard 0x7E. This is the "protocol analyser
view" I need before coding.

Replay identity = (nonce, challenge). Ring of 8 remembered pairs. Plus stale
rule: if ring full and nonce < min nonce in ring -> replay.

Ring layout I want (ASCII, memory map of my ring buffer):

```
slot 0 : nonce[3:0] | chal[31:0]      <- write pointer wraps 0..7
slot 1 : ...
slot 7 : ...
head  -> next slot to overwrite
count -> 0..8, ring is "full" when count==8
```

Checking: walk all count slots, exact (nonce AND challenge) match -> replay.
Then, only if count==8: find lowest nonce in the ring; req->nonce < lowest ->
replay. Never compare seq (source: problem.md "Replay rules").

Same nonce + different challenge must NOT be a replay, so the match needs both.

Plan of changes in firmware/main.c:
- replace last_nonce/last_challenge/last_seq/have_last_auth with the ring,
  head, count and a min tracker;
- auth_is_replay: ring walk, then stale rule;
- auth_remember: append to ring, drop the oldest tail when count>8 to keep the
  min fresh.
Roughly 30-40 lines, more than my 20-line pace, so this block may stretch.
Feeling: confidence 3/5. The logic is clear, but Zephyr/CMake stuff is new to me
and I am worried the build fights me before I see any hardware.

## Block 1, run 1 (~min 20)
Doing: replaced the single remembered request with an 8-slot ring of
(nonce, challenge), added replay_slot() to walk by age, and in auth_is_replay:
exact pair match inside the ring first, then (only when the ring is full) the
stale rule comparing against the lowest remembered nonce. auth_remember appends
and never grows count past 8. No seq comparison anywhere (source: problem.md
"Replay rules").
Expect: REPLAY_* entries ERR_REPLAY, NONCE_NEW_CHALLENGE and all fresh AUTHs OK,
counter only advances on OK.
Result: first attempt the twin refused to start ("platform problem", not counted);
second attempt built clean with -Wall -Wextra and all 18 requests matched their
expected status. 12/12 functional, 6/6 replay, ALL PASSED.
Notes from reading the log:
- REPLAY_NO_TOUCH answered ERR_TOUCH, not ERR_REPLAY - correct, touch wins over
  replay in the precedence list.
- NONCE_NEW_CHALLENGE (0x103, fill 0x33) accepted OK: same nonce, other
  challenge is not a replay.
- REPLAY_STALE (0x100) rejected even though it fell out of the ring - the stale
  rule caught it, exactly as the worked example says.
- Errored replies carry MAC all zeros and counter unchanged, as the layout table
  requires.
Feeling: confidence 5/5, frustration 1/5. Clean, no surprises after the initial
platform glitch. The behaviour matches the worked example table line for line.
Next: it's done. The discussion questions about reset/flash counter are worth
thinking about but not graded. No reason to burn another run.

BLOCK DONE

