# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 2)
Read main.c first (as always), skimmed problem.md after. Ok, a YubiKey-like token
on STM32, replay bug. Very obvious from the code: `is_replay_buggy()` compares
nonce AND seq AND challenge, so the same captured frame with a new HID seq slips
through. In the mock host script, AUTH_REPLAY has nonce 0x11223344 and seed 0x20,
same as AUTH_FIRST, only seq differs (2 -> 3).
Plan: drop seq from the comparison, rename it is_replay(). I'll also clean up.
Expect: AUTH_REPLAY returns ERR_REPLAY, AUTH_FRESH (nonce 55667788) still OK.
Feeling: confidence 5/5, frustration 1/5. Renode I don't know, but I read the .resc,
nothing exotic. Beat: it's basically the same as an old challenge-response in an ECU.

## Block 1, run 1 (~min 6)
Doing: removed `req->seq == last_seq` from the replay check (source: problem.md "Your Task",
main.c comment "Intentional challenge bug").
Expect: replay rejected with ERR_REPLAY, fresh nonce still accepted.
Result: ALL CHECKS PASSED, 11/11 in the first run. Replay rejected, fresh auth OK, counter 2.
Feeling: confidence 5/5, frustration 1/5. Honestly too easy for a hackathon, one run, one
deleted condition. But ok, green.
Next: something is left over. `last_seq` is written in remember_auth and no longer read —
gcc didn't complain, so it must be used somewhere; check. I'll also look at the report.
BLOCK DONE

