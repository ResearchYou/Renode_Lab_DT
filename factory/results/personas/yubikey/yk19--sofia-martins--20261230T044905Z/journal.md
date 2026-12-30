# Journal of Sofia Martins

## Block 1 (~min 0)
Doing: read problem.md and main.c carefully. The task: write persist_state and restore_state. Notes on wording:
- "record": magic + counter + replay_count + replay_next + 8 ring pairs + CRC-8. Sector 1 has RECORD_SLOTS=53 slots.
- Helpers: record_from_state, record_to_state, record_is_blank, record_valid, record_read, record_write, flash_erase_sector1.
- Warning in statement: fresh sector reads 0x00000000 (not blank), so before the first write we must erase. A slot is free only when record_is_blank() is true (magic 0xFFFFFFFF).
- At most 2 erases per power-up. FLASH_PROGRAM needs every AUTH accepted since power-on still present at cut, so do not erase during a power-up after accepting writes — append to a blank slot. Erase is safe at boot (compaction) and only if the sector is full (53 slots > ~14 auths per boot, so normally not needed).
- "counter": auth_counter. Newest record = valid record with highest counter. "two different states never have the same counter" so a strict > comparison is safe.
- Unclear terms I noted: "ring" is the replay window array replay_ring; "stale rule" is in auth_is_replay (given). "snapshot" = record. "wear" = erase count.

Plan (math/layout):
- record slot address: 0x08004000 + slot * RECORD_WORDS*4.
- restore_state: scan all 53 slots, keep valid record with max counter. If found: record_to_state, then erase sector and rewrite that newest record into slot 0 (compaction: leaves all slots blank after slot 0 for future appends, uses 1 erase). If none: set empty initial state (counter=0, count=0, next=0, zero ring) and erase sector so slots become blank for the first persist.
- persist_state: record_from_state; find first record_is_blank slot, record_write there. If no blank slot: erase sector and write slot 0. Report failures with uart_puts.

Expect after writing: STATE_IN_FLASH green on first run (persist), then restore should recover across cuts.

Typing check: writing ~40 lines; that may push the block slightly over pace (30). I will write restore first in this block, persist next block if needed. Actually both fit under 60 hard allowance; I will keep it compact.

## Block 1, run 1 (~min 8)
Doing: implemented persist_state (append to first blank slot, erase only if no blank) and restore_state (scan all slots, pick valid with max counter, compact by erasing and rewriting newest into slot 0; if none, clear state and erase).
Expect: first run probably has some flash checks maybe green or reveals issues with erase/compaction. Let me run once.

Result: all 32/32 checks green on the first run! STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR all pass (erases per power-up 1, 1, 1). Every request check is green too.
Feeling: confidence 5/5, relief 5/5. I was worried about the "fresh sector is not blank" trap and the wear limit, but erasing once at boot in restore_state and once only as a fallback in persist_state stayed within the limit.
Language notes for the lab: "slot is neither blank nor valid is not free and holds no state" took two readings to parse; "compact" is not defined in the problem but the concept of rewriting the newest record into a clean sector is clear from the helpers. Also "a variable outside .data and .bss does not survive either" was clear enough once I mapped it to RAM vs flash.
Next: done, no further runs needed.

BLOCK DONE