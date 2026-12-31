# Journal of Ana Georgescu

## Block 1 (~min 0)
Read problem.md once completely and skimmed renode/README.md (Renode is new to me; the register map and cargo.log format are clear enough). The page format and Hamming code word are standard SECDED, just with the check bits shifted to the low 11 bits and bits 12..15 forced to 1. Wrote cl_pure.c: crc32, prot_xor/cl_code, flip_place/cl_correct, cl_pack, cl_check, cl_newer. Followed the depot rule literally: blank check first, then SECDED decode (syndrome 0 + parity odd = bit 11 flip; syndrome valid + parity odd = correct; syndrome !=0 + parity even = two flips BROKEN; syndrome outside 3..1995 or power of two >1024 = BROKEN), then CRC and lpn < 96.
Ran `check`: 25/25 sample cases pass, including pack_zero, pack_pattern, correct_one, check_flip_lpn, check_mark_packed and the newer edge cases. Typing came to 127 lines; the harness charged 31.8 min for this block, so I will keep the next blocks tighter.
Notes for mentors: the pure part is fair but the problem statement is dense; students will need to be told that the depot rule means CRC/lpn after correction, and that bits 12..15 are ignored. Renode behaviour itself is not visible to the character beyond the report.
Next: fill in cl_flash.c (status, write enable, program, erase with busy polling via k_sleep) then the out-of-place FTL and mount scan.
Feeling: confidence 4/5, energy 4/5.
BLOCK DONE

## Block 2, run 1 (~min 48)
Doing: filled in cl_flash.c (status 05, write enable 06, program 02 with 4+256 frame, erase 20, busy poll with 1 ms k_sleep, fail bit). Wrote cl_ftl.c: mount scans all 256 pages, detects marked sectors via page0 byte255, treats any non-blank page as used (so a torn page after a cut is never reprogrammed), rebuilds map with cl_check and cl_newer over all sectors including marked ones post-depot rule, global next_seq above the highest decoded seq. Writes allocate a blank page in an unmarked sector, pack and program; reads go through cl_check to correct a flip.
Expect: build + host tests green, answers/stored/program-once/marks/durable/torn/correct/image; maybe some torn edge I missed.
Note for mentors: cl_start reads 256 pages over SPI; on real hardware that is fine (a few ms/page, under the 1 s mount limit) but worth mentioning. Also the starter's `address()` uses page<<8, correct.
Run-twin now.
Result: build failed, forgotten #include "cl_pure.h" in cl_ftl.c (implicit cl_check). My mistake, compiler caught it. Added include and rerunning.
Feeling: confidence 4/5, slight annoyance at myself.

## Block 2, run 2 (pass)
Result: 24/24, all checks green on seed 1187380351 (first actual run; run-1 was the build typo). R9 235/235. Empty/damaged/full never needed at level 1, as stated.
Mentor realism notes:
- The twin behaves like a normal NOR flash for the parts it models: busy bit in status, fail bit until next op, FF array until busy ends. What real hardware would differ on: per-page program time varies and worst case 3 ms / erase 400 ms is modelled only as fixed/typical presumably; no SPI wire time, no read-disturb or retention; power cut inside a program leaves an arbitrary prefix, which is fair for a first approximation but real NOR tends to leave scrambled/partially-programmed bits within bytes rather than a clean prefix. Also reset clears all RAM and RTC backup registers, whereas on an nRF52/STM32 with a battery or retained RAM you would keep the map or at least a dirty flag; students should be told this explicitly.
- Marked sectors: factory-bad mark on page0 byte255. The statement says a marked sector is still read by the depot, which is a nice trap; my mount includes marked sectors in the map but never allocates there.
- API realism: Zephyr SPI framing here is fine; a direct flash driver using spi_transceive with per-op buffers is idiomatic enough, though real code would use the flash API / device driver model. No erases needed at level 1 means erase() is written but untested by the twin; students may not implement it and still pass, which is fine for a level-1 lab.
- What students will struggle with most: the SECDED code word bit order and the depot rule on torn code words (cut 202..249), and remembering that a torn page is non-blank so it cannot be reprogrammed. The hint ladder looks well aimed at exactly those.
- `check` is fast and matches the twin; the report is readable from the top.
Session solved in two blocks (about one hour of session time, two twin runs including the build typo). Would adopt for the hackathon warm-up with the README note on reset semantics.
Feeling: confidence 5/5, satisfied.
BLOCK DONE

