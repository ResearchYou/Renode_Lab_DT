# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, the starter main.c, token_protocol.h, stm32f4.h, linker.ld, startup.s and the Renode script + MockUSBHIDHost.cs.
Protocol (CRC->CMD->TOUCH->REPLAY precedence, MAC over challenge||nonce||counter) and the RAM ring look correct in the starter.
So the real work is the flash layer: 4 stubs (flash_erase_sector1, flash_program_word, persist_state, restore_state), and "persist after every accepted AUTH".
Quick realism notes for mentors, before writing anything:
- Real YubiKey does the HMAC in the key's own silicon; a RAM "resident secret" in a readable flash image is toy, fine for the lab.
- Real STM32F4 flash needs the flash interface clock (RCC_AHB1ENR bit 8 FLITFEN) before FLASH_* registers respond; the starter never sets it and stm32f4.h doesn't define it. Renode will probably not care.
- Real MCU flash sector 1 is 16 KiB like this, but every AUTH rewriting the whole sector (erase 16 KB per touch) is what a real token would NOT do: it appends a small record and erases only when the sector is full (wear levelling / append log). If the grader numbers allow it I'll do an append log with monotonic seq and a checksum, and erase only when the sector fills.
- stm32f4.h has `TOKEN_MAX_RECORDS   (FLASH_SECTOR_1_SIZE / REC_SIZE)` expecting a REC_SIZE macro that nothing defines - hint that a record log is the intended design.
- Also in the mock: `MOCK_STATUS_TOUCH_PRESENT` "stays set while the token still holds the request" - in the mock it stays set per script row, not cleared on ACK_OUT; harmless here.
- check/tests: brief lists no `check`; no firmware/tests dir.

Design decision: record = append-only log in sector 1, 56-byte payload (counter u32, count u32, next u32, 8 x (nonce u32 + challenge 32)) + seq u32 + magic u32 + crc32 u32 = 64 bytes = 16 words. 16384/64 = 256 records. Scan at boot for highest seq with valid magic+crc; erase only if no room. On power loss mid-append the CRC/seq scan picks the previous record.

Expected: tests run-twin once after writing the flash code.

## Block 1, run 1 (~min 15)
Doing: implemented flash_unlock (FLITFEN, cache off, keys), flash_erase_sector1 (SER/SNB=1/PSIZE x32/STRT, BSY poll, verify all 0xFFFF_FFFF), flash_program_word (PG, write, poll, read-back), persist_state (append 14-word record: magic, seq, counter, ring, CRC-32), restore_state (scan, newest valid seq wins). Added REC_SIZE/TOKEN_MAX_RECORDS and the missing FLASH_ACR bits in stm32f4.h. NOT erasing on every AUTH - append only, erase only when the sector is full, because on a real board a 16 KB erase per touch is the wear killer and the header's TOKEN_MAX_RECORDS / REC_SIZE says a record log was intended. First boot (sector all 0x00 in Renode) => state_slot=-1 => erase before first record (trap 1 handled).
Expect: reset after AUTH_103, restore prints counter=4 ring=4, all 24 checks OK.
Result: run-twin would not start - it says the 264 changed lines this block already cost ~66 minutes against a 60-minute session budget, so the clock is out. Never got to see a compile, let alone the power-cut run. Frustrating: the flash record only had to be 14 words for exactly this reason and the driver plus record code is simply longer than 80 lines. Note for the lab: the typing pace charge makes a 60-minute session impossible for anyone who writes an append-log flash driver in one go; a student would write stubs, compile, then fill one function at a time.
Feeling: confidence 3/5 in the code (uncompiled, unreviewed by the compiler), frustration 4/5.
Next: none - session clock is gone. If there were time: build, check warnings, then run.
BLOCK DONE