# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md completely. Notes in my own words:
- This is bare-metal C, no printf. Board emulates a YubiKey-like security token (YubiKey not defined except "real hardware security token", okay).
- Abbreviations: HID = USB Human Interface Device (defined in glossary). MAC = message authentication code (defined). CRC-8 = checksum polynomial 0x07 (defined, though I only know "checksum" loosely). YK-MOCK/YKMOCK1 are names. "REPLAY" is described by the story, not formally in glossary but explained in Rules.
- Rules: checks in order: (1) bad CRC/magic/version/guard -> ERR_CRC; (2) unknown command -> ERR_CMD; (3) AUTH without touch -> ERR_TOUCH; (4) AUTH replay -> ERR_REPLAY.
- Replay iff:
  R1: pair (nonce, challenge) is in ring of last 8 accepted pairs (when full, new replaces oldest);
  R2: ring is full and nonce < every nonce in ring (strictly lower, "lower than every").
- Worked example: after 4 pairs (N,a)(N+1,b)(N+2,c)(N+3,d): (N+3,x) is new pair, not replay; (N-1,y) not replay because not full. After 9th accepted, (N,a) is replaced.
- Sequence number never matters. Counter only rises on accepted AUTH. Rejected request changes neither counter nor ring.
- Need to change: auth_is_replay, auth_remember (ring of 8 pairs), and order in handle_auth: touch before replay.
- Starter passes 26/32. Plan: run starter once to see the report baseline, then implement.

Wording I found unclear / had to assume:
- "the last TOKEN_REPLAY_WINDOW (8) accepted pairs of nonce and challenge" — I understand it as a circular buffer of 8 structs, each with nonce + 32-byte challenge. "oldest" means the one accepted earliest.
- "nonce lower than every nonce in it" — uint32 comparison, strictly `<` all.
- "pair in the ring" for a non-full ring means compare only occupied entries.
- In request table, row 29 `RING_FORGETS_NINTH`: request 17 again is OK because its pair left and its nonce is not lowest. Let me check: after requests 14-23 accepted, ring holds 8 pairs; request 17 is old, replaced by later ones, and its nonce > lowest (N+5), so not stale. Right.

## Block 1, run 1 (~min 4)
Ran the untouched starter. Result: 26/32, exactly the 6 failures in the brief: REPLAY_NEXT_SEQ, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ, REPLAY_STALE, REPLAY_IN_WINDOW, RING_HOLDS_EIGHT. UART shows the starter accepted the replays with the counter going up. Feeling: baseline makes sense, confidence 3/5.

## Block 1, edit 1 (~min 10)
Doing: replaced the single last_nonce/last_challenge/last_seq/have_last_auth with a ring:
  ring_nonce[8], ring_challenge[8][32], ring_count (0..8), ring_next (next slot to write, wraps mod 8).
- auth_remember writes at ring_next, advances ring_next = (ring_next+1) mod 8, increments ring_count up to 8. So the 9th accepted pair writes slot 0 and evicts the oldest.
- auth_is_replay: (R1) loop over ring_count entries and compare nonce == ring_nonce[i] AND same_challenge (by my rule, seq ignored); (R2) if ring_count == 8, return replay iff for every i, req->nonce < ring_nonce[i]. Strict `<` because the table says STALE_BOUNDARY nonce N+5 equal to lowest is OK.
- handle_auth order: `if (!touch) ERR_TOUCH; else if (auth_is_replay) ERR_REPLAY;` so touch is rule 3 and replay rule 4.
Expect: all 32 green. In particular REPLAY_NO_TOUCH stays ERR_TOUCH because touch is now checked first; BAD_CRC still checked before handle_auth; RING_FORGETS_NINTH is OK.
Feeling: nervous about my C array indexing, confidence 4/5.

## Block 1, after run 2 (~min 15)
Result: 32/32, all green, 6 fixed and none broken. The UART log shows the replays now get ERR_REPLAY with the counter unchanged, REPLAY_NO_TOUCH is still ERR_TOUCH, and RING_FORGETS_NINTH is OK. The build had no warnings.
I checked the ring trace on paper: the 9th accepted pair writes slot 0 and evicts the oldest; after AUTH_FRESH the ring contains nonces N+6..N+13, so request 17 (N+6) left the ring but is not below the minimum (equal), hence OK.
Feeling: relieved, confidence 5/5.
Things I noticed about the lab wording: several terms (HID, nonce, MAC, CRC-8, touch, YubiKey) were defined in the glossary, which helped. "ring" and "stale" are not in the glossary but are explained in Rules; "pair" means (nonce, challenge) and the sequence number truly never matters. I initially wondered whether "lower than every nonce" meant <= but the worked example and STALE_BOUNDARY row made it clear it is strict <.
Session passed. Writing feedback.