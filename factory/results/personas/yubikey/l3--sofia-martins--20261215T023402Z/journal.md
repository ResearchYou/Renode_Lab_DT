# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading the problem statement carefully. Things I have written down that I do not understand yet and should look up or ask about:

- "STM32F4 Discovery", "Renode" - names of the board and the simulator, OK.
- "USB HID" - I know USB, not HID. The statement says the firmware just sees fixed 64-byte reports, so fine.
- "MAC" - the glossary says it is a keyed mix over challenge || nonce || counter. OK, the code already has make_lab_mac.
- "CRC-8" - glossary says polynomial 0x07, start 0. The code already has token_crc8. OK.
- "Ring" - is a FIFO with 8 entries, searched as a whole. The code already has auth_is_replay/auth_remember. Good.
- "stale rule" - a nonce < lowest nonce among the 8 stored pairs is a replay, but only when the ring is full (8 stored). Worked example uses 0x0FF etc. I checked the example: after AUTH_109 the ring holds 0x103..0x109 and 0x103/0x33; lowest = 0x103; 0x100 < 0x103 -> stale; 0x103/0x43 equal, not <, pair not stored -> fresh. Consistent with the code.
- "task" says level 2.1 is already in the level 3 starter and the work is the flash persistence. So what is left is the four TODO functions in main.c.
- "flash" - I do not know flash on an STM32. The statement refers to "RM0090 section 3.9 (FLASH_KEYR, FLASH_CR SER / SNB / STRT / PG, FLASH_SR BSY)" but I do not have that manual. The comments in main.c and the define names in stm32f4.h are my only source. I will follow the comments literally and check the address: sector 1 at 0x08004000, 16 KiB, so words at 0x08004000 .. 0x08007FFC.
- "ELF" / "LoadELF" / ".bss AT > RAM" - the statement explains that the linker file must keep `> RAM AT > RAM` so the reset does not zero sector 1. I will not touch the linker file.
- "TOKEN_MAX_RECORDS (FLASH_SECTOR_1_SIZE / REC_SIZE)" in stm32f4.h - REC_SIZE is not defined anywhere I can see. If I use TOKEN_MAX_RECORDS in main.c I must define REC_SIZE first (and main.c includes stm32f4.h BEFORE any local define, so the macro is expanded only when used - it should be fine if I define REC_SIZE in main.c before using it). I will just compute my own record count instead, to avoid depending on something undefined.

Plan for the flash record, on paper before coding:
- One record = 4 header words + 8 pair slots * 9 words (1 nonce + 8 challenge words? no - challenge is 32 bytes = 8 words, so nonce + 8 = 9 words) + 1 checksum word.
- Actually simpler: serialise the ring in slot order 0..7, each slot as nonce (1 word) + 32 challenge bytes (8 words) = 9 words. 8 slots = 72 words. Plus header: magic, seq, counter, replay_count, replay_next = 5 words. Plus checksum word = 78 words = 312 bytes.
- 16 KiB = 16384 bytes / 312 = 52 records. Each accepted AUTH appends the next record, so after 52 accepted AUTHs I will have to erase and start again. The script has far fewer than 52 accepted AUTHs, but I should handle the wrap.
- Wait: is this "record" idea right? The statement says "Choose your own record format in sector 1". And after a reset I need the NEWEST valid record. The newest is the one furthest into the sector (highest address) with valid magic/checksum. Hmm, but how do I know a word was erased vs written? Erased reads 0xFFFFFFFF. A record's first word is magic, which is not 0xFFFFFFFF, so I can scan records from the start and stop at the first slot with an empty (0xFFFFFFFF) magic word. Records with a bad checksum (e.g. a power cut in the middle of the write) are skipped? Careful: if the power cut hits in the middle of a record write, the newest record could be incomplete - I should take the last COMPLETE record.
- Alternative simpler layout that avoids scanning pairs: one record at the start only, erase-and-rewrite each time. But the trap says erase sector 1 first, always; and erasing every accepted AUTH would work but is slow and wears flash. Appending is the sane thing. But the prompt to "erase first, always" in the hint topics suggests they expect erase before programming at all. I will erase once at start: if the first record slot does not look empty (i.e. it is not 0xFFFFFFFF), erase sector 1. Hmm - "erase sector 1 first, unconditionally". OK, I will just erase at the very first boot? No - that would wipe state saved before a power cut! The state has to survive the reset, so I cannot erase at boot unconditionally. The trap says: a word that was never erased reads 0x00000000, programming it "succeeds" but the read-back is not what you wrote. So: check the read-back; if programming fails because the slot was not erased, erase sector 1 and retry. That matches "erase before you program" and keeps survival across reset. I will do that: in persist_state, if the next slot is not empty (first word != 0xFFFFFFFF ... but never-erased flash reads 0x00000000, also != 0xFFFFFFFF), erase sector 1 and start at record 0.

Hmm, wait. If the sector has never been erased, record 0's first word reads 0x00000000 in Renode, not 0xFFFFFFFF. On first boot restore_state must NOT treat 0x00000000 as a valid record (magic won't match), fine, and the next slot 0 must be considered non-empty -> erase. Good.

Checksum over the record: I can use token_crc8 over the bytes, or a simple word XOR-sum. CRC-8 over 300 bytes is fine and I already have the function. A "checksum" is not "consumed" by anything, it is just data. Byte access to flash addresses: I can read flash via a pointer (volatile const uint32_t *) - flash is memory-mapped at 0x08000000. Writing must go through flash_program_word.

Hands-on part I am unsure about: the FLASH register dance. From the comments:
- unlock: FLASH_KEYR = FLASH_KEY1; FLASH_KEYR = FLASH_KEY2;
- erase: FLASH_CR |= FLASH_CR_SER | (1 << SNB_SHIFT) | FLASH_CR_PSIZE_X32 ... but the comment also mentions STRT: "FLASH_CR with SER (sector erase), SNB (sector number 1), PSIZE and STRT, and poll FLASH_SR BSY until it clears". STRT is bit 16, a start trigger. And SNB is bits 3..6 so sector 1 = 1 << 3. After polling BSY clear, clear SER.
- Should I clear FLASH_SR errors before? I'll write FLASH_SR = FLASH_SR_ERRORS | FLASH_SR_EOP (write 1 to clear) before setting CR. Hmm, I am not sure whether the register is read/write-1-to-clear. In the simulator it may be plain state. I'll try without first and see the read-back.
- program: FLASH_CR |= FLASH_CR_PG | FLASH_CR_PSIZE_X32; *(volatile uint32_t *)addr = word; poll BSY; clear PG; read back.
- lock again at the end: FLASH_CR |= FLASH_CR_LOCK. Not strictly necessary but clean.

Time budget: block has ~30 changed lines. The four functions will be more than 30 lines once written; I will write the flash helpers first, run, then the record logic next block.

Actually let me think again about the size of the record. 390 bytes for a 16 KiB sector is only ~52 records, which is OK. I could also store just replay_count and replay_next as needed.

One more thing to check in the protocol: "A rejected request changes neither the counter nor the ring" - the starter's handle_auth only calls persist_state() on OK, good.

OK: first code, the two low-level functions flash_erase_sector1 and flash_program_word, plus a small unlock helper. I will leave persist_state/restore_state empty this block and run to see the baseline (should fail LOW_NONCE_NOT_FULL etc. after the reset) - actually the baseline run also tells me whether the starter compiles and how the report looks. Let me first run the untouched starter? That costs a run out of 16. The statement says a token that forgets flash fails exactly three checks. I'd rather spend the run on my first flash attempt. Let me write erase + program and the record logic all now? That is more than 30 lines... The rule is 30 lines per block fits; more is allowed but costs time (60 lines = 40 min of a 60-min budget!). Hmm. So I must keep block 1 to about 30 lines.

So block 1: only flash_erase_sector1 + flash_program_word (about 30 lines). But they are not called by anything yet (persist_state empty), so a run would just show the baseline. Still useful: confirms the build and that the baseline fails only the three flash checks.

Let me write the two functions.

## Block 1, run 1 (~min 15)
Doing: wrote `flash_unlock`, `flash_lock`, `flash_wait_busy`, `flash_erase_sector1` and `flash_program_word` (sources: comments above the TODO stubs in main.c and the FLASH_* define names in stm32f4.h). I followed the comment literally: unlock with the two keys, clear the error/end-of-operation flags, set SER + SNB=1 + PSIZE=x32, set STRT, poll BSY, clear SER/STRT. For programming: PG + PSIZE, write the word, poll BSY, clear PG, read back and compare. `persist_state()`/`restore_state()` are still empty so nothing uses them yet.
Expect: the firmware compiles, and the check list shows the three flash-related failures the statement predicts (LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ) and nothing else.
Note: `TOKEN_MAX_RECORDS` in stm32f4.h uses `REC_SIZE`, which is defined nowhere. I am not using it for now.
Result: build OK (two "defined but not used" warnings as expected since nothing calls the functions yet). Exactly the three failures the statement predicted: LOW_NONCE_NOT_FULL (counter 1 instead of 5), REPLAY_DISTANCE_2, REPLAY_SAME_SEQ. The UART after the reset shows `AUTH seq=7 ... counter=1`, so the RAM was cleared and restore_state did nothing. POWER_CUT check passes (the log shows HOLD after 6 and RESUME at), so that one is about the harness.
Feeling: confidence 4/5, frustration 1/5. The baseline is exactly as described, which makes me trust the statement's description of the traps.
Next: write persist_state/restore_state with an append-only record format; erase sector 1 if the next slot is not blank (covers the never-erased 0x00000000 case), and wrap around with an erase when the sector is full.

BLOCK DONE

## Block 2, record format on paper (~min 28)
Record (all little-endian 32-bit words):
- w0 magic 0x594B4C33 ("YKL3")
- w1 sequence number (so I can tell which record is newer; equals auth_counter normally)
- w2 auth_counter
- w3 replay_count
- w4 replay_next
- w5..w76 eight slots, slot i: nonce word + 8 challenge words (byte 31 of the challenge is the last of those 8, so NONCE_LAST_BYTE is stored too), ring order 0..7
- w77 checksum: token_crc8 over the first 308 bytes (I already trust that function from the frame code)
Record = 78 words = 312 bytes. Records per sector = 16384 / 312 = 52.
Append at slot `next_slot`. Before writing: if next_slot >= 52, or slot's w0 != 0xFFFFFFFF, erase sector 1 and start at slot 0. Never-erased sector reads 0x00000000 so the very first persist erases (trap 1). After a reset the sector is NOT erased so the state survives.
restore_state: scan all 52 slots, a slot is valid if w0 == magic, crc matches, replay_count <= 8, replay_next < 8; keep the valid one with the highest sequence number. A half-written record (power cut during a write) fails the crc and is skipped. If none: RAM state stays zero, next_slot = 0. Otherwise copy into auth_counter/replay_ring/replay_count/replay_next and next_slot = best + 1.

Let me write it now. I will try to keep it under ~50 lines (this block is 28 min in, 32 left).

## Block 2, run 2 (~min 42)
Doing: added REC_MAGIC/REC_WORDS/REC_SLOTS, `rec_crc` (token_crc8 over the record bytes), `slot_to_words`/`words_to_slot`, `persist_state` and `restore_state` as written on paper above. Changed about 105 lines (more than 30, so this block probably costs more than 20 minutes... I will see).
Expect: the three failing checks turn green; counter continues at 5 after the reset; if it still fails I will print what restore_state found (slot, counter) over UART.
Feeling: confidence 3/5 before the run - the flash register sequence has never been exercised yet, and the "erase" result only checked two words of the sector.
Result: run-twin refused to start: "Typing the 92 lines you changed this block has taken about 61 minutes, which uses up the 32 minutes left in the session. There is no time left for a run." So the code is written but has never been compiled or run; I did not get to see whether it works. The harness counts 92 changed lines (the helpers, both functions and the comments), I underestimated how fast I could type.
Feeling: frustration 4/5 - the whole session budget went to typing, and I have no idea if the flash code compiles or works. Confidence that it works: maybe 3/5 on paper, 0 evidence.
Lesson for me: next time write the functions in two small blocks and keep the run for the end of the block.
Next: none possible - time is up.

BLOCK DONE

