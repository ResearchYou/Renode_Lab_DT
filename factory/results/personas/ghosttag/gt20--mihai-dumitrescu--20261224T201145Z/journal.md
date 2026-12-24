# Journal of Mihai Dumitrescu

## Block 1, start (~min 0)
Read problem.md twice and the starter/header/tests. Plan: SipHash first, verify with check, then ratchet/payload/verify, then journal boot/next. I like that the starter already has little-endian helpers and CRC32 done; I will not touch the contract files.
Typing TODO 1 (SipHash-2-4) using the checkpoints in problem.md. Expect all 64 vectors to pass, later checks still red.
Result: check-01: all 64 SipHash vectors pass on the first try. Good, the round/key setup matched the checkpoints in the problem statement.
Then implemented TODO 2 (ratchet_step) with domain 0x52 and lanes 0/1, computing both halves into next_key before memcpy back. check-02: epoch-16 known answer matches.
Feeling: confidence 4/5, frustration 1/5. The SipHash checkpoint table was very helpful.
Next block: TODO 3 (payload/EID/MAC) and TODO 4 (verification).

## Block 2 (~min 40-80)
Doing: implemented build_with_epoch_key (EID domain 0x45 over 0x45||epoch||sector, MAC key XOR 0x4d/0x41/0x43/0xa7 at bytes 0/7/8/15, MAC over bytes 0..19) and verify (header checks, epoch <= 1,000,000, EID and MAC compared via XOR diff with no early exit). Factored derive_mac_key helper.
Expect: wire contract area all green, worked 28-byte packet matches.
Result: check-03: SipHash and wire contract 70/70, no warnings, object inspection accepted.
Feeling: confidence 4/5, frustration 1/5. Pattern from the worked packet made the MAC/EID layout unambiguous.
Next: journal record helpers and ghost_state_boot (the big part).

## Block 3 (~min 80-158)
Doing: implemented journal helpers (slot_is_erased, record_is_valid, append_record with erase/commit order, reserve_lease) and ghost_state_boot (two-page scan, CRC/magic/commit validation, uncertain-slot rule including the last-slot slot0-of-other-page case, conservative +32 ratchet, reservation). Had to trim lines because my first edit was 182 typed lines, over the 140 hard allowance; moved next_payload to next block. Also fixed a -Werror=maybe-uninitialized on best_key with an initializer.
Expect: journal checkpoints 1-3 green, boot records visible in dumps; next_payload still stub so later areas red.
Result: check-05: checkpoints 1-3 pass (10/11 checkpoint checks; only the next_payload one fails). Fresh worked record matches byte-for-byte, torn-body boot recovers to epoch 48 and writes resume 64 at slot 2, skipping the torn slot.
Feeling: confidence 3/5, frustration 2/5. Typing budget was a surprise; the compiler warning took one extra round.
Next: implement ghost_state_next_payload, then run the full sample suite.

## Block 4, start (~min 158)
Doing: implemented ghost_state_next_payload (argument/lease checks, reserve at epoch==lease_end before emitting, emit from epoch_key, advance epoch once and ratchet once).
Result: check-06: PROTOCOL_TESTS failures=0, all sample areas green including torn body, corrupted record, rollover, 2000-epoch endurance. Object inspection accepted.
Next: run the full twin now that the sample suite is green.
Expect: fleet validation passes; tag 1 recovers without epoch reuse and energy stays <=80.
Result: run-twin passed all 10/10 checks, score 10/10. GHOST_VALIDATION passed=1 ... replays=30 recovered=1 energy=35/80. Tag 1 recovered at epoch 48 after the power cut (resume 64, newest committed record was resume 16 plus the invalid slot), clone and replay rejected, all 6 tags rotated.
Feeling: confidence 5/5, frustration 1/5. The twin wait was long (55 minutes), but the report and logs were clear. The lab matched the contract almost word for word.
Next: done; write final feedback if requested.
BLOCK DONE

