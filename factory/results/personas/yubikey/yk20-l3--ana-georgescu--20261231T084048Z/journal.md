# Journal of Ana Georgescu

## Block 1, before run 1 (~min 4)
Read the whole statement and the starters. This is a simple append-only log in sector 1: 53 slots, each record carries counter + ring + CRC. Plan:
- persist_state: build record, find first blank slot (record_is_blank), write it; if none free, erase sector once and write slot 0.
- restore_state: scan all slots with record_valid, pick highest counter, record_to_state. If no valid record (fresh simulator sector is 0x00000000, so not blank), erase the sector once so the first persist has a blank slot.
At most one erase on first boot and none afterwards, well under 2 per power-up. Total accepted AUTHs across the run is ~15, so the 53 slots never fill.
Expect: likely all green on the first run, unless the checks expect compaction at boot or something about erases I am missing (hint list mentions "compact at boot, after loading" but I should not need it with only 15 records).
Feeling: confidence 5/5, calm. Real chip reads 0xFF on erased flash; Renode reading 0x00 is a simulator quirk worth noting for mentors.

## Block 1, after run 1 (~min 12)
Result: 32/32, all green first try. Erases per power-up 1, 0, 0 (the first-boot erase of the never-erased sector, as expected); slots 0..14 used sequentially.
Notes for mentors:
- This took far less than the 20-minute block; the statement is accurate and the worked example matches the log exactly.
- The only non-obvious simulator detail is that fresh sector 1 reads 0x00, so you must erase if there is no valid record; real STM32F4 flash reads 0xFF and record_is_blank would already be true. Students who assume 0xFF will fail the first boot.
- Renode running at "no 0.6s" and the 28 requests are consistent; no hardware weirdness beyond the 0x00 erase state.
- The API helpers are clean and match real flash semantics (program-once, sector erase); nothing looked unrealistic apart from the 0x00 fresh flash.
- Not needed here, but the hint list's "compact at boot" and "newest is highest counter" only become necessary once slots fill (~53 auths); this scenario never approaches that. A variant that fills the sector would exercise compaction and the failed-write/erase path.
Done: task passed. No hints used.

BLOCK DONE