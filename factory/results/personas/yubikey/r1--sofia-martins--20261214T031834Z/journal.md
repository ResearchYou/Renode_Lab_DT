# Journal of Sofia Martins

## Block 1, before any run (~min 0-10)
Reading. Abbreviations in problem.md I do **not** find defined anywhere: HID (host? host-interface-device?), HID-report, "MAC" (in my units MAC = multiply-accumulate; here it seems to be a 32-byte authenticator, they say "MAC over challenge || nonce || counter"), "nonce", "CRC". "YubiKey-like" I guess is a brand of security key. "Replay" is used but not explained. I am noting these instead of guessing.
From normal text: a nonce is a number used once. The math of the attack: the token remembers last_nonce, last_seq, last_challenge (`main.c` lines 12-16) and rejects only if
  replay(r) = (r.nonce == last_nonce) AND (r.seq == last_seq) AND equal(challenge, last_challenge).
The transport seq (the HID sequence number) should not matter for a *replay*, so the AND with seq must go.
Test script (`MockUSBHIDHost.cs` lines 50-56): seq 1 GET_INFO, seq 2 AUTH nonce 0x11223344 seed 0x20, seq 3 AUTH SAME nonce+challenge but new seq -> expects ERR_REPLAY, seq 4 fresh nonce -> expects OK. So exactly the seq condition is what breaks it. AUTH_FRESH has a different nonce anyway, so removing the seq test should not hurt it.
Expected fix: `return req->nonce == last_nonce && same_challenge(...);`
Before changing anything I want one baseline run to see the report format.

## Block 1, run 1 (~min 11)
Doing: nothing changed yet, baseline.
Result: confirmed, exactly as predicted: seq 3 = same nonce 0x11223344 and same challenge, only seq is new (2 vs 3), token answers OK and the host logs SECURITY_FAIL. Report shows 10 PASS and the FAIL "Replay rejection (intentional challenge bug exposed)".
Feeling: confidence 3/5, frustration 2/5. The logic part is clear. But "MAC" and "CRC" are still black boxes for me, and the report talks about `logs/run-01.log` / `output/report.html` which I cannot open without a shell.
Done in `main.c`: removed the `req->seq == last_seq` conjunct from `is_replay_buggy`, wrote the condition as nonce AND same_challenge.

## Block 1, run 2 (~min 16)
Doing: removed the seq condition there.
Expect: AUTH_REPLAY -> ERR_REPLAY, 11/11 PASS.
Result: passed. seq 3 now gets status=ERR_REPLAY, counter stays 1, the host logs "CHECK AUTH_REPLAY OK", fresh AUTH still OK, report says "All checks passed", 11/11 PASS.
One thing I checked before believing it: the ERR_REPLAY reply has an all-zero MAC. In `main.c` the error path calls `token_response_init`, which zeroes the whole 64-byte report and never fills `mac`, so that is the normal error format, not a second bug. The CRC is still OK.
Feeling: confidence 5/5, frustration 1/5. The maths of the condition is right: compare request content, not transport.
Confidence in my own understanding lower: `last_seq` is still stored in `remember_auth` but nothing reads it now. Might be nice for a log line, but unused.
Note for feedback: report.md/mock only say "replay" without defining it, and MAC is never glossed. The 11 checks include one that is not in `report.html`'s table order (host_auth_replay missing from the table, though the console shows it).
BLOCK DONE

