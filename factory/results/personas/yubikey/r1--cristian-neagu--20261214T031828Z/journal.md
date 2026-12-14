# Journal of Cristian Neagu

## Block 1, run 1 (~min 2)
Doing: read problem.md and main.c. The replay check `is_replay_buggy` compares nonce, seq AND challenge. Problem says replay with a new transport seq must be rejected, so seq should not matter (source: problem.md "Your Task").
Expect: baseline red on replay only.
Result: exactly that — 10 PASS, 1 FAIL "Replay rejection". Report tells me replay accepted seq=3.
Feeling: confidence 4/5, frustration 1/5. This is a 2 a.m. freebie.

## Block 1, run 2 (~min 5)
Doing: removed `req->seq == last_seq &&` from is_replay_buggy (source: problem.md, and the comment right above the function says it out loud). One line.
Expect: AUTH_REPLAY returns ERR_REPLAY, all green.
Result: 12/12 PASS, "ALL TOKEN SECURITY CHECKS PASSED". Replay gets ERR_REPLAY and counter stays 1, fresh auth works and goes to 2.
Feeling: confidence 5/5, frustration 0/5. Done in two runs, going back to pizza.

## Block 1 summary
Fix = one line in `is_replay_buggy` (firmware/main.c:114): replay identity is (nonce, challenge), the HID seq is transport and changes on every replay. Two runs total, zero hints.

BLOCK DONE