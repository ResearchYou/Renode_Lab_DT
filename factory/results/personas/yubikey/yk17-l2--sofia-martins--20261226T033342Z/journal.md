# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. First I wrote down the definitions I had to look up:
- token is a mock USB device; request and answer are 64-byte frames.
- HID = USB Human Interface Device (glossary), MAC = message authentication code (glossary), CRC-8 = checksum poly 0x07 start 0 (glossary), nonce = number the host raises for every new AUTH (glossary). "stale" is not in the glossary, but the Rules explain it: ring full and nonce lower than all eight nonces in the ring.
- "ring" is defined in Rules as the token's memory of the last 8 accepted (nonce, challenge) pairs; when full, a new pair replaces the oldest.

The task asks me to change three things in firmware/main.c:
1. auth_remember(req): keep last 8 accepted (nonce, challenge) pairs.
2. auth_is_replay(req): return 1 if replay (pair in ring OR (ring full AND nonce < every nonce in ring)), else 0.
3. handle_auth: check touch before replay, because Rules order is 1 CRC/magic/version/guard, 2 cmd, 3 AUTH without touch, 4 replay.

Starter code has last_nonce, last_challenge, last_seq, have_last_auth; problem says delete them once nothing uses them.

Problem step 2 says run the firmware once and it should pass 26 of 32. I will do that first to see the report format.

Feeling: calm but a bit worried about pointers/structs in C (I am used to floats). The maths of the ring is simple: FIFO of capacity 8.
Next: run twin baseline.

## Block 1, run 1 (~min 5)
Doing: baseline run, untouched starter (as problem.md step 2 says).
Expect: 26 of 32 pass.
Result: exactly 26/32, as stated. Failed the 6 replay checks (REPLAY_NEXT_SEQ, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ, REPLAY_STALE, REPLAY_IN_WINDOW, RING_HOLDS_EIGHT). Counter never stopped, and the status codes look right for the passing ones.
Feeling: confidence 3/5, frustration 1/5. Good that the baseline matches the text; nothing surprising. The report phrasing (mac=NONZERO) is clear enough.

Before coding, my equations for the ring (capacity W = TOKEN_REPLAY_WINDOW = 8):
- State: array nonce[i], challenge[i] for i in 0..7; count c in 0..8; write index k in 0..7 (next slot to overwrite, i.e. oldest when c=8).
- remember(pair): put at slot k; k := (k+1) mod 8; c := min(c+1, 8).
- replay(req): if exists i < c with nonce[i] = req.nonce AND challenge[i] = req.challenge -> 1.
  If c = 8 and req.nonce < min_{i=0..7} nonce[i] -> 1. Else 0.
  Note: compare all 32 challenge bytes, not the sequence number (seq never matters).
- Checks order in handle_auth: first !touch -> ERR_TOUCH, then auth_is_replay -> ERR_REPLAY. CRC and command are already before handle_auth in process_report.

Feeling: the equations are easy; the only C risk is array-of-arrays syntax and keeping index types consistent with uint32_t. I will write it plainly with two arrays instead of a struct of pairs, since I am less sure with pointers to structs.
Next: edit firmware/main.c.

## Block 1, run 2 (~min 10)
Doing: replaced last_nonce/last_challenge/last_seq/have_last_auth with ring_nonce[8], ring_challenge[8][32], ring_count, ring_index. Wrote auth_is_replay as the pair search + stale rule when ring_count == 8, and auth_remember as write-at-ring_index then advance modulo 8 and saturate count. Swapped handle_auth so !touch gives ERR_TOUCH before auth_is_replay gives ERR_REPLAY.
Expect: all 32 checks pass, including REPLAY_NO_TOUCH staying ERR_TOUCH and RING_FORGETS_NINTH staying OK. typing-left says 30 typed lines, exactly the pace, so block still costs 20 min.
Feeling: confidence 4/5, frustration 1/5. I am a little nervous about 2D array indexing in C and about whether ring_count could stay wrong, but the loop bounds look right: when count=8 we search all 8 and check min over 8.
Next: run-twin.

## Block 1, run 2 result (~min 15)
Result: 32/32 checks pass, 6/6 task checks, verdict pass. The six previously failing checks turned green and none of the 26 broke. REPLAY_NO_TOUCH stayed ERR_TOUCH (because touch is now checked first), RING_HOLDS_EIGHT is ERR_REPLAY, RING_FORGETS_NINTH is OK, STALE_BOUNDARY is OK.
Feeling: confidence 5/5, frustration 1/5. Relieved: the C array indexing and modulo worked first try.
Next: write feedback and finish.

## Final notes on wording (as requested)
- The problem is mostly clear. Terms "HID", "nonce", "challenge", "MAC", "CRC-8", "guard byte", "touch", "YubiKey" are all defined in the glossary.
- "stale" is not in the glossary, but the Rules define it precisely ("ring is full and the nonce is lower than every nonce in it"), and the worked example makes it concrete.
- "ring" is not in the glossary either; it is defined inline in Rules. The table row "AUTH_103" etc. is explained by the paragraph before it.
- Abbreviations in code: `seq` (sequence number) is obvious from the request table; `rsp` = response is not explicitly listed, but starts as `token_response_t rsp` so clear.
- I did not need any hints. The classification of the 6 failing baseline checks by the hints in the report was accurate.
- Small ambiguity: the task says "Change three places" and also says delete the starter variables "once nothing uses them". I read this as part of change 1/2, not a fourth change. Also "The rules want the other order" (line 35) is clarified by Rules list on lines 99-104, which puts touch (3) before replay (4).

BLOCK DONE

