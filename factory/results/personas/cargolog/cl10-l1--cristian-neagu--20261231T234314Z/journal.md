# Journal of Cristian Neagu

## Block 1 (~min 0-38)
Skimmed problem.md once, jumped straight to "Where to start". Wrote all five pure functions in cl_pure.c: CRC32, the Hamming code word (positions 3,5,6,7... skipping powers of two), correction with overall parity bit, pack/unpack, and the newer comparison with a signed difference.
Ran `check`: 25/25 sample cases green, including the code word examples E1 and the torn/cut cases. Good start, leaderboard brain happy.
Feeling: confidence 4/5, frustration 1/5. Annoyance: I burned 95 typed lines in one go and the harness says the block costs 38 minutes. Need to write less per block, maybe compact edits.
Next: flash driver (status, write enable, program, erase) then the FTL map.
## Block 2 (~min 38-58)
Wrote the missing flash driver bits: read status (`05`), write enable (`06`), page program (`02`) and sector erase (`20`), polling busy bit with a 1 ms sleep and returning false on the fail bit. Reused the starter's `address()` and `frame()` helpers.
Ran `check` just to confirm it still compiles and the pure tests stay green (25/25). Didn't cost a twin run.
Feeling: confidence 4/5, frustration 1/5. Annoyed the harness minimum block is 20 minutes even though I only typed 29 lines.
Next: the FTL — mount scan, map, out-of-place writes, read with correction.
## Block 3 (~min 58-81)
Wrote cl_ftl.c: cl_start scans all 256 physical pages, detects marked sectors from byte 255 of page 0, decodes pages with cl_check, and keeps the highest-sequence copy per logical page. Writes go to the next blank page in an unmarked sector with next_seq++; reads re-read the live page and correct via cl_check. No erase at all, since level 1 says there is room.
`check`: builds and 25/25 pure tests still green. First twin run next.
Expect: answers/stored/program-once/marks/durable/torn/correct/image mostly green; hoping the scan is fast enough for the 1 s ready limit.
Feeling: confidence 3/5, frustration 1/5. Not sure about cl_start timing.

## Block 3, run 1 (~min 81)
Result: run-twin passed 12/12 checks, 24/24 points on the first run. Pure host suite 235/235; durable, torn, correct and image all green.
Feeling: confidence 5/5, frustration 1/5. Very fast loop: ~16 s sim, no need to debug. Pizza and leaderboard points secured.
Next: done.
BLOCK DONE

