# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, then the protocol header, main.c and the mock host source.
Doing: nothing edited yet. Two things jump out before I write a line:
- `handle_auth` checks replay first, touch second. problem.md says touch wins over
  replay ("Precedence ..."), but the script (line 100) expects REPLAY_NO_TOUCH =>
  ERR_TOUCH. So the handler's order - CRC, CMD, touch, replay - is the correct one,
  and only the starter's one-request replay check is broken. The task text ("it also
  checks touch before the replay check, so a replay without touch answers ERR_TOUCH")
  reads like that is the bug, but the script says otherwise. I follow the script.
- Ring: an 8-slot array of (nonce, challenge), `same_challenge` already exists.
Stale rule: replay = pair in the ring, OR (ring full AND nonce < lowest stored nonce).
On accept, overwrite the lowest entry.
Expect: at most a couple of failing rows on the first run (bad CRC path / precedence).
Feeling: confidence 4/5, the semantics are clear.
Next: write the ring.

## Block 1, run 1 (~min 12)
Doing: ring array + auth_is_replay / auth_remember (pair match over all 32 challenge
bytes, stale rule only when full and strictly lower), removed the last_* statics; also
swapped touch/replay precedence to match the script and aligned the frame buffer.
Expect: build to pass; the precedence rows decide.
Result: build failed - bare-metal toolchain has no `__align`, `__attribute__((aligned))`
needed. My mistake, not the lab's.
Feeling: confidence 4/5, frustration 1/5. That was a 30-second fix.
Next: fixed the attribute, run again.

## Block 1, run 2 (~min 17)
Doing: rebuilt with `__attribute__((aligned(8)))` on the request buffer and a static,
aligned response struct.
Expect: all 24 rows green if the precedence reading was right.
Result: all green - 24/24, 16/16 functional, 6/6 replay, 2/2 precedence.
The two rows I worried about behaved as in the script: REPLAY_NO_TOUCH -> ERR_TOUCH,
UNKNOWN_CMD -> ERR_CMD. So the task text in "Your task" ("answers ERR_TOUCH instead
of ERR_REPLAY" described as a bug) is the trap for participants; the script and the
headed "Precedence" list in "Replay rules" are the source of truth. Worth a line in
the README for students.
Feeling: confidence 5/5, a bit of irritation about the contradiction.
Next: nothing to change. Mentor notes on realism.

## Block 1, realism notes (for the other mentors, ~min 19)
- `rsp` on the stack at 4-byte alignment: `MOCK_IN_WORD` is a 32-bit pointer and the
  host snapshots while the token may still be writing, so the report struct should be
  static + aligned (done above). On real USB (OTG) the same "the controller reads the
  buffer while you fill it" problem exists, so it is a fair lesson, but the starter
  should not teach it by accident.
- Check happens per request inside the host; a real HID stack would see one report per
  interrupt and the ring would need a mutex/critical section. Here it is single-threaded
  with `while(1)` polling MOCK_STATUS, which is fine but hides the concurrency of a real
  product.
- The stale rule with a full ring is NOT what a real token does. YubiKey/nRF keep the
  counter in flash and compare the nonce strictly against it (and the MAC also covers
  a per-device challenge); a plain nonce must be monotonically increasing, which is why
  STALE_BOUNDARY ("equal to the lowest" is fresh) accepts a *second* request with a
  nonce it has already seen but a new challenge. Replay of the same pair is caught, but
  an attacker can burn counter values by sending new challenges with the same/low nonce.
  That inconsistency should be a discussion point, not only left implicit in the code.
- `auth_counter` is a RAM variable, so after a reset every counter value comes back;
  in a real token the counter lives in flash and is written before the answer leaves.
- The MAC is a home-made mix. Fine for teaching, but participants with crypto habits
  will look for HMAC. problem.md already says so.
- `__align` does not exist in this toolchain; the header used `__attribute__((packed))`
  so `__attribute__((aligned))` is the matching style - one failed build row for anyone
  copying a Keil/MDK habit.

BLOCK DONE

