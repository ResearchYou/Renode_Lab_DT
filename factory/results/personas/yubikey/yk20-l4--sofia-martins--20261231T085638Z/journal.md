# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and firmware/main.c. What I understood:
- Each record is 77 words; 53 slots per sector, 106 slots total (sector 1 = slots 0..52, sector 2 = slots 53..105).
- A power cut can tear a record or partially erase a sector. Torn records are not valid. A sector after an interrupted erase has the first 1 KiB blank and the rest damaged.
- persist_state must always leave a valid record with the old state until the new record is fully written.
- restore_state must load the highest-counter valid record and must NOT erase or overwrite it while running.
- Rules for erasing: only when a sector is full, or the other one is full, or the first erase of a sector, or repeating an interrupted erase. Full = no blank first word in any slot.

Ambiguities I notice (noted literally):
- "erase a sector only when it is full or when the other one is": I read this as "the sector itself is full, or the other sector is full".
- In this simulator a never-erased sector reads 0x00000000, so record_is_blank() is false for every slot on first boot, even though it is not really full of records.
- "stale rule" and "ring" are explained in the protocol section; "HID", "MAC", "CRC-8", "YubiKey" are in the glossary. "PSIZE x32", "SNB" in the driver comments are not defined anywhere, but the driver is given so I can use it.

My plan (math/write-up first, as usual):
Let newest valid slot be n, its sector s = n / 53. Invariant: sector s holds the newest record, the other sector s' may be old/full.
1. persist: build rec from state. If a valid record exists, look for a blank slot in sector s; if found, write there. If sector s has no blank slot, erase the OTHER sector s' (it is full/old, and s holds the only copy), then write the new record into the first slot of s'. On first boot (no valid record), erase sector 1 and write slot 0.
2. restore: scan all 106 slots for valid records, pick highest counter, load it. Do not erase or rewrite anything at boot (hint topic said "do not tidy up at boot" - I saw the hint topic list in my brief, so I will try this). If none, leave state empty; persist handles the first erase.
3. After an interrupted erase, the erased sector's first slot is blank; when the other sector is full, my persist erases that sector again, which the rules allow as repetition/other-full.

First run result (~min 5): 13/16 as problem said. Red: CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY. The log lost counter 12 and counter 41 and reset to counter 1 after cuts. I see the level 3 code erases sector 1 while it holds the only record (at boot restore too), which matches ALWAYS_A_COPY.

## Block 1, run 1 (~min 10)
Change made: added active_sector/have_record; restore scans all 106 slots, loads highest counter and remembers which sector it is in, without erasing or writing; persist writes in a blank slot of active_sector, and only when active_sector is full erases the OTHER sector and writes there. First boot (no valid record) erases sector 1 and writes slot 0.
Equations/invariant: active sector always contains the newest valid record. Erase is only called on the other sector (or on first boot with no valid record), so before/during erase a valid old record still exists. Cut inside record write leaves a torn slot (first word not blank) and old valid record in an earlier slot. Cut inside erase leaves old sector intact, and next boot restore picks it again; then persist re-erases the target because active sector is still full.
Expect: all 16 green (or maybe FLASH_WEAR complains about erasing again after an interrupted erase; rules allow repetition).
Result: 16/16 green! CUT_TWICE, CUT_IN_ERASE and ALWAYS_A_COPY all fixed; no check broken. The log still prints "TOKEN: FLASH WRITE FAILED" on torn writes but the state recovers from the previous valid record and the counter continues (165.9 ms last answer, still under limit).
Feeling: confidence 5/5, relieved. The math invariant was right: never erase the sector holding the newest valid record, and do not touch flash at boot unless there is no valid record at all.
Next: done.

BLOCK DONE