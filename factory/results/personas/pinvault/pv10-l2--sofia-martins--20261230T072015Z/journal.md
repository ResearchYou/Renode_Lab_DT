# Journal of Sofia Martins

## Block 1, start (~min 0)
Doing: read problem.md carefully and the given files. Terms I had to look up in the statement: "entry", "manager", "PIN in force", "slot", "page", "turnover", "torn", "cut" are defined in section 2. "CRC" and "nibble" are not defined in the terms table; I know nibble is 4 bits from the digit-in-nibble example `0x00123456`, and the starter code shows CRC-32 on three words (the last word is the check). "bounce" is explained by the 5 ms / 25 ms rule. "HUB_OP" and "HUB_NEW" are in vault_hub.h.
Math/design notes:
- Store = 2 pages, each 128 words = 32 records of 4 words. Record = (seq, type<<24|slot<<16|free16, free32, CRC32). Free payload = 16 + 32 = 48 bits per record.
- State to keep: wrong (16 bits), tampered (1 bit), 16 PINs * 24 bits = 385... no: 16+1+384 = 401 bits. 9 records * 48 = 432 bits, enough for a full snapshot.
- Plan: a committed page starts with 9 REC_COPY chunks (slot field = chunk index 0..8, consecutive seq). Then at most 23 event records. On turnover: erase the other page, write the 9 copy chunks, then the event. If cut during erase/copy, the old page still has a complete snapshot/copy and `journal_open` ignores the incomplete new page. If cut inside an event record, CRC fails (CRC written last); skip that torn slot and continue at the next slot (programming only clears bits, so we must not reuse a torn slot).
- Wrong entries need `REC_TRY` before showing WRONG (battery rule). Right OPEN ends row; manager OPEN also clears tampered (use slot 15 in REC_OPEN). CHANGE writes REC_PIN with new 24-bit PIN and resets wrong.
- Lock: tamper must become true at 100 ms after real opening (>=25 ms; <=5 ms bounces ignored); schedule lock_tick. In tampered state every entry LOCKED and uncounted except manager OP_OPEN right => OPEN, tamper cleared. Lock-out still beats manager.
- Constant time: `pin_equal` is branchless; `entry_is_right` must read all 6 digits through the same path, using `state.pin[slot]`, including empty slots (nibble 15 never equals a digit). Wrong branch identical for all wrong entries.
Result: no code changed yet; design written down.
Feeling: confidence 3/5 on the maths and page design, frustration 2/5 because CRC and nibble were not in the terms table and `renode/README.md` seems older than the problem (says store word index 0..4095 and no erase, while vault_hub.h says 0..255 and has HUB_NV_ERASE). I will trust vault_hub.h/problem.md.
Next: implement journal.c two-page snapshot and events, then test with `check`.
BLOCK DONE

## Block 2 (~min 55)
Doing: started `journal.c` by keeping the old helpers and adding the bit-packing for a state snapshot (16-bit wrong, 1-bit tampered, 16 x 24-bit PINs = 401 bits) split into 9 chunks of 48 bits (16 bits in word 1 low half, 32 bits in word 2). Added `put_bits`, `get_bits`, `state_pack`, `state_unpack`, `chunk_from_state`, `chunk_to_state`.
Expect: file still compiles with the old level-1 `journal_open`/`journal_append` (new helpers are not called yet, so maybe `-Wunused` warnings), old tests still pass until I replace open/append.
Result: no run yet; 52 typed lines this block (cost 34.7 min).
Feeling: confidence 3/5, frustration 3/5. The bit loop is simple but I keep checking whether 401 bits really fits in 9*48=432. The old journal functions are still there, so the file is half old and half new — messy but I don't want to lose the old parts until the new ones are ready.
Next: rewrite `journal_open` to find the complete copy block, unpack state, replay events, and skip torn records; then turnover in `journal_append`.

## Block 3 (~min 90)
Doing: wrote the new `journal_open` with `rec_read`, `rec_valid`, `copy_block`, `apply_event`. It picks the page whose 9-copy block is complete and has the larger starting `seq`, unpacks the state, replays valid events whose sequence is the expected next one, skips torn non-erased record slots without reusing them, and falls back to page 0 with factory PINs if no complete copy block exists.
Expect: old `journal_append` is still the level-1 one, so it writes at global word `next*4` and has no turnover; the 200-record test will still fail until append is replaced. But `journal_open` should compile.
Result: no run this block (52 typed lines, 34.7 min). I checked the torn-slot case: after an invalid CRC slot we set `next = i+1` and keep `seq` unchanged, so the next event goes after the torn slot.
Feeling: confidence 3/5, frustration 4/5. The page-selection branch `page = (c0 && c1) ? ...` is the part I re-checked three times; I hope I did not mix up which page owns which base `seq`.
Next: replace `journal_append` with erase-other-page + 9 copy chunks + event write.

## Block 4 (~min 109)
Doing: replaced `journal_append` with `rec_write` and turnover: when `next >= 32`, erase the other page, pack the full state into 9 `REC_COPY` chunks with consecutive `seq`, switch page, then write the event record. For `REC_PIN` the new PIN is in word 2; wrong count is in word 1 low 16 bits.
Expect: `check` should compile with no warnings and the 200-record journal test should pass.
Result: `check` passed: all samples passed, journal kept 200 records, a PIN and the mark of a tampering. Typed 23 lines this block, 20 min.
Feeling: confidence 4/5, relief 4/5. The first real test is green. I still need to write my own cut tests in the journal test later because the sample test does not actually cut inside a store operation.
Next: modify `lock.c` for PIN-in-force comparison, lock-out, manager/tamper, lid timing, and PIN change.

## Block 5 (~min 138)
Doing: changed `lock.c` to compare against `state.pin[slot]` (PIN in force), added `answer_open`/`answer_wrong`, checked lock-out first, added the tampered-state branch (all LOCKED except right manager OPEN which clears tamper), and added PIN change (`HUB_OP_CHANGE` reads `HUB_NEW(0..5)` into a 24-bit PIN, writes `REC_PIN`, answers CHANGED, bolt unchanged). I also drafted the lid timing in `lock_next_ms`/`lock_tick`/`lock_lid`, but when I checked `typing-left` it was 70/60 typed lines, so by the rule I reverted the lid part to the level-1 version and will retype it next block.
Expect: firmware builds (old lid TODO still there), visits/PIN-change/lock-out logic ready; lid tamper not active yet.
Result: `typing-left` after revert: 44 lines, 29.3 min. No twin run yet because lid is still TODO.
Feeling: confidence 3/5, frustration 3/5. I thought the whole lock change would fit in 60 lines but the lid code pushed it to 70; reverting it feels slow, but at least the block is valid.
Next: retype lid timing: >=20 ms pulse (safe between 5 and 25) schedules tamper at rise+100 ms; commit REC_TAMPER in lock_tick; lock_next_ms wakes for bolt/tamper.

## Block 6 (~min 179)
Doing: retyped the lid timing in `lock.c` (26 typed lines, 20 min): `lock_lid` treats >=20 ms as long (grader uses 5 or 25), schedules tamper at rise+100 ms; `lock_tick` commits `REC_TAMPER`; `lock_next_ms` wakes for bolt or lid/tamper. Ran `run-twin`.
Result: build PASS, trusted-inputs PASS, but native-tests FAIL: 9 cases. Five were `pin_now returned 16777215` (=0x00FFFFFF) for an empty slot: my 24-bit snapshot turned `HUB_PIN_EMPTY` 0xFFFFFFFF into 0xFFFFFF. I fixed `state_unpack` to map 0xFFFFFF back to `HUB_PIN_EMPTY`. Two were `cut-9-after-32-journal_open: returned 11` and `cut-10-after-32-journal_open: returned 11`. The simulation checks did not run because the host suite failed.
I added a cut loop to `tests/test_journal.c` and `check` passed it, but I realize my test does not truly stop the processor after the cut (later `hub_write`s still reach the store), so it is not yet a real torn-write test. Also my test starts after 200 records, not at the first turnover from the initial 32-record page 0.
Feeling: confidence 2/5, frustration 4/5. The empty-slot bug is clear and fixed, but "returned 11" for cuts 9 and 10 at the 32-record turnover is a mystery. 9 and 10 make me think of the 9 copy-chunk records, so my snapshot might make `journal_open` see a state the host does not accept, or my true cut test is too weak.
Next: make the cut test really stop writes after the cut and start from a fresh store with 32 records (initial page 0, first turnover), then see what state comes back at cut 9/10.
BLOCK DONE

