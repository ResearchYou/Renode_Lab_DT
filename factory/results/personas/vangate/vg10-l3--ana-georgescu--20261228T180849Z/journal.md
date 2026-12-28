# Journal of Ana Georgescu

## Block 1, before run 1 (~min 4)
Read problem.md once, then gw_uds.h/.c, gw_seedkey.h and main.c. The level-3 TODO is all inside gw_uds.c; levels 1-2 look already implemented and I won't touch them.
Implemented in gw_uds.c:
- gw_uds_tick: lockout expiry at delay_end_us (clears attempts); extended-session S3 expiry strictly > 5 s (default session, forget seed, keep unlocked/attempts).
- 27 01/02: length -> subfunction -> lockout (37) -> seed/key checks. One-shot seed, xorshift32 step on 27 01, 67 02/unlock on right key, 35 on wrong, 36 + 2 s lockout on third wrong, 22 without seed. Treated a wrong key as consuming the seed (a seed is good for one key). Question for myself: does the tester expect seed to stay valid after a wrong key? Spec says one key, so consumed.
- 2E D0 10: 2E order as written in problem.md, stores write_offset, 6E D0 10.
Expect: host native-tests cover timing/lockout and security; twin shift should pass.
Note on starter realism: main.c is reasonable Zephyr CAN usage; the busy `while (can_send(...))` with IRQ lock in the main loop is a bit heavy but okay for a gateway demo. No hints needed yet.

## Block 1, after run 1 (~min 26)
Result: all green first try. 253/253 host cases, 15/15 checks, 26/26 points, verdict pass. No hints used.
Feeling: confidence 5/5, frustration 1/5. The spec is unusually precise; the only ambiguity I had to decide was whether a wrong key consumes the seed, and "a seed is good for one key" settled it and the host suite agrees.
Mentor notes: the starter already has, and later levels keep graded, the CAN routing, E2E validation, cluster packing, door routing, ISO-TP both directions and UDS 0x10/0x22. If this is really used at the start of level 3, an attendee only edits gw_uds.c and sees the whole shift pass, which is fine for a 1.5-2 h level-3 segment but most of the learning happened in levels 1-2. Realism: Renode's CAN timing matches the 50 ms window cleanly; the 0x210 change never tests >20 ms because the forward thread queue is empty. On real hardware I'd care about the blocking IRQ-off region in main.c around gw_cluster_build and about the forever retry loop on can_send; fine for this bench.
Students will struggle with: the negative-response ordering for 27 and 2E (13/12/37 vs 22/35/36), strict > 5 s S3 boundary, and one-shot seed semantics. A short table in the statement already covers these; a hint on ordering is likely needed for some.
BLOCK DONE